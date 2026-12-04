(function () {
  'use strict';

  const meta = document.getElementById('triagem-meta');
  if (!meta) return;

  const dataUrl = meta.dataset.dataUrl || '/nacionais/controle/triagem/data';
  const openRncUrl = meta.dataset.openRncUrl || '/nacionais/controle/rnc-aq/abrir-rnc';
  const rncsByPnUrl = meta.dataset.rncsByPnUrl || '/nacionais/controle/rnc-aq/rncs-by-pn';
  const updateRncUrl = meta.dataset.updateRncUrl || '/nacionais/controle/rnc-aq/atualizar-rnc';

  const tbody = document.getElementById('triagem-tbody');
  const searchInput = document.getElementById('triagem-search');
  const countEl = document.getElementById('triagem-count');
  const actionCard = document.getElementById('triagem-action-card');
  const actionBqrLabel = document.getElementById('triagem-action-bqr-label');
  const modalAbrirRnc = document.getElementById('modal-abrir-rnc');
  const modalAtualizarRnc = document.getElementById('modal-atualizar-rnc');
  const atualStep1 = document.getElementById('atualizar-step-1');
  const atualStep2 = document.getElementById('atualizar-step-2');
  const abrirRncButton = document.getElementById('action-abrir-rnc');
  const atualizarRncButton = document.getElementById('action-atualizar-rnc');
  const alertaQualidadeButton = document.getElementById('action-alerta-qualidade');
  const rncSaveButton = document.getElementById('rnc-save-btn');
  const rncCancelButton = document.getElementById('rnc-cancel-btn');
  const atualizarBackButton = document.getElementById('atualizar-back-btn');
  const atualizarSaveButton = document.getElementById('atualizar-save-btn');
  const atualizarCancelButton = document.getElementById('atualizar-cancel-btn');
  const refreshButton = document.getElementById('triagem-refresh');
  const firstPageButton = document.getElementById('t-pg-first');
  const prevPageButton = document.getElementById('t-pg-prev');
  const nextPageButton = document.getElementById('t-pg-next');
  const lastPageButton = document.getElementById('t-pg-last');
  const pageLabel = document.getElementById('t-pg-label');
  const pageInfo = document.getElementById('t-page-info');
  const toast = document.getElementById('rnc-toast');
  const toastMessage = document.getElementById('rnc-toast-msg');

  if (!tbody || !searchInput || !actionCard || !actionBqrLabel) return;

  let allItems = [];
  let filteredItems = [];
  let currentBqrItem = null;
  let currentActionItem = null;
  let currentAtualBqrItem = null;
  let selectedAtualizarRnc = null;
  let activeIconBtn = null;
  let tPage = 1;
  let tSortKey = null;
  let tSortDir = 'asc';

  const T_PAGE_SIZE = 25;
  const T_KEYS = ['bqr', 'data', 'part_number', 'part_name', 'qtd', 'descricao', 'marca', 'modo_falha', 'colaborador', 'triagem_nac', 'tipo', 'status'];
  const tSortHeaders = document.querySelectorAll('th[data-sort-key]');

  function escHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function closeActionCard(shouldResetItem) {
    actionCard.classList.add('hidden');
    activeIconBtn = null;
    if (shouldResetItem !== false) {
      currentActionItem = null;
    }
  }

  function isItemTriaged(item) {
    return Boolean(item && (Number(item.is_triaged) === 1 || String(item.triagem_nac || '').trim()));
  }

  function itemHasMatchingRnc(item) {
    return Boolean(item && Number(item.has_matching_rnc) === 1);
  }

  function syncActionButtons(item) {
    const triaged = isItemTriaged(item);
    const hasMatchingRnc = itemHasMatchingRnc(item);

    if (abrirRncButton) {
      abrirRncButton.title = triaged
        ? 'Este BQR já está vinculado a uma RNC.'
        : hasMatchingRnc
          ? 'Abrir uma nova RNC para este BQR, mesmo com RNC existente para o part number.'
          : 'Abrir nova RNC para este BQR.';
    }

    if (atualizarRncButton) {
      atualizarRncButton.title = triaged
        ? 'Este BQR já está vinculado a uma RNC.'
        : hasMatchingRnc
          ? 'Selecionar uma RNC existente para este part number.'
          : 'Nenhuma RNC existente encontrada para este part number.';
    }
  }

  function openActionCard(iconBtn, item) {
    const rect = iconBtn.getBoundingClientRect();
    currentActionItem = item || null;
    actionBqrLabel.textContent = item && item.bqr ? item.bqr : '';
    syncActionButtons(item || null);
    actionCard.classList.remove('hidden');

    const cardRect = actionCard.getBoundingClientRect();
    const cardWidth = Math.max(cardRect.width, 176);
    const cardHeight = Math.max(cardRect.height, 0);
    let left = rect.left;
    let top = rect.bottom + 4;

    if (left + cardWidth > window.innerWidth - 8) {
      left = window.innerWidth - cardWidth - 8;
    }
    if (left < 8) {
      left = 8;
    }
    if (top + cardHeight > window.innerHeight - 8) {
      top = Math.max(8, rect.top - cardHeight - 4);
    }

    actionCard.style.top = top + 'px';
    actionCard.style.left = left + 'px';
    activeIconBtn = iconBtn;
  }

  function showToast(message) {
    if (!toast || !toastMessage) return;

    toastMessage.textContent = message;
    toast.classList.remove('hidden');
    window.setTimeout(function () {
      toast.classList.add('hidden');
    }, 4000);
  }

  function populateAbrirRncModal(item) {
    const confirmBqr = document.getElementById('rnc-confirm-bqr');
    const confirmPn = document.getElementById('rnc-confirm-pn');
    const confirmPartName = document.getElementById('rnc-confirm-pname');
    const confirmQtd = document.getElementById('rnc-confirm-qtd');
    const defeitoInput = document.getElementById('rnc-defeito-input');
    const saveError = document.getElementById('rnc-save-error');

    currentBqrItem = item;
    if (confirmBqr) confirmBqr.textContent = item.bqr || '';
    if (confirmPn) confirmPn.textContent = item.part_number || '';
    if (confirmPartName) confirmPartName.textContent = item.part_name || '';
    if (confirmQtd) confirmQtd.textContent = item.qtd != null ? item.qtd : '';
    if (defeitoInput) defeitoInput.value = '';
    if (saveError) saveError.classList.add('hidden');
  }

  function openRncModal() {
    if (!modalAbrirRnc || typeof modalAbrirRnc.showModal !== 'function') return;

    if (!currentActionItem) {
      showToast('Selecione um BQR na tabela para abrir a RNC.');
      return;
    }

    if (isItemTriaged(currentActionItem)) {
      showToast('Este BQR já está vinculado a uma RNC.');
      return;
    }

    populateAbrirRncModal(currentActionItem);
    modalAbrirRnc.showModal();
  }

  function renderStatusBadge(item) {
    const status = String(item && item.status ? item.status : '').trim()
      || (isItemTriaged(item) ? 'Triado' : itemHasMatchingRnc(item) ? 'RNC existente' : 'Aguardando');
    let badgeClass = 'badge badge-sm badge-outline';

    if (status === 'Triado') {
      badgeClass = 'badge badge-sm badge-success';
    } else if (status === 'RNC existente') {
      badgeClass = 'badge badge-sm badge-warning';
    } else {
      badgeClass = 'badge badge-sm badge-info badge-outline';
    }

    return '<span class="' + badgeClass + '">' + escHtml(status) + '</span>';
  }

  function renderAtualizarRncList(rncs, qtdBqr) {
    const listEl = document.getElementById('atualizar-rnc-list');
    if (!listEl) return;

    if (!rncs.length) {
      listEl.innerHTML = '<p class="text-center opacity-50 py-4">Nenhuma RNC encontrada para este part number.</p>';
      return;
    }

    listEl.innerHTML = rncs.map(function (item) {
      return '<button class="btn btn-ghost btn-sm justify-start text-left w-full atualizar-rnc-item gap-3 py-2 h-auto" '
        + 'data-rnc="' + escHtml(item.rnc_aq) + '" '
        + 'data-qtd-atual="' + escHtml(item.qtd_total) + '" '
        + 'data-qtd-bqr="' + escHtml(qtdBqr) + '">'
        + '<span class="font-mono text-xs font-semibold text-primary min-w-[6rem]">' + escHtml(item.rnc_aq) + '</span>'
        + '<span class="text-xs opacity-70">Qtd atual: ' + escHtml(item.qtd_total) + '</span>'
        + '<span class="text-xs opacity-50 truncate">' + escHtml(item.part_name || '') + '</span>'
        + '</button>';
    }).join('');

    listEl.querySelectorAll('.atualizar-rnc-item').forEach(function (button) {
      button.addEventListener('click', function () {
        const confirmBqr = document.getElementById('atualizar-confirm-bqr');
        const confirmRnc = document.getElementById('atualizar-confirm-rnc');
        const confirmQtdBqr = document.getElementById('atualizar-confirm-qtd-bqr');
        const confirmQtdAtual = document.getElementById('atualizar-confirm-qtd-atual');
        const confirmQtdNova = document.getElementById('atualizar-confirm-qtd-nova');
        const saveError = document.getElementById('atualizar-save-error');

        selectedAtualizarRnc = {
          rnc_aq: button.dataset.rnc,
          qtd_atual: parseInt(button.dataset.qtdAtual, 10) || 0,
          qtd_bqr: parseInt(button.dataset.qtdBqr, 10) || 0,
        };

        if (confirmBqr) confirmBqr.textContent = currentAtualBqrItem.bqr || '';
        if (confirmRnc) confirmRnc.textContent = selectedAtualizarRnc.rnc_aq || '';
        if (confirmQtdBqr) confirmQtdBqr.textContent = selectedAtualizarRnc.qtd_bqr;
        if (confirmQtdAtual) confirmQtdAtual.textContent = selectedAtualizarRnc.qtd_atual;
        if (confirmQtdNova) confirmQtdNova.textContent = selectedAtualizarRnc.qtd_atual + selectedAtualizarRnc.qtd_bqr;
        if (saveError) saveError.classList.add('hidden');
        if (atualStep1) atualStep1.classList.add('hidden');
        if (atualStep2) atualStep2.classList.remove('hidden');
      });
    });
  }

  function openAtualizarRncModal() {
    const stepTitle = document.getElementById('atualizar-step-title');
    const listEl = document.getElementById('atualizar-rnc-list');

    if (!modalAtualizarRnc || !listEl || typeof modalAtualizarRnc.showModal !== 'function') return;
    if (!currentActionItem || isItemTriaged(currentActionItem)) {
      showToast('Este BQR já está vinculado a uma RNC.');
      return;
    }
    if (!itemHasMatchingRnc(currentActionItem)) {
      showToast('Nenhuma RNC existente encontrada para o part number deste BQR.');
      return;
    }

    currentAtualBqrItem = currentActionItem;
    selectedAtualizarRnc = null;
    if (atualStep1) atualStep1.classList.remove('hidden');
    if (atualStep2) atualStep2.classList.add('hidden');
    if (stepTitle) stepTitle.textContent = 'BQR: ' + escHtml(currentAtualBqrItem.bqr || '');
    listEl.innerHTML = '<div class="flex justify-center py-6"><span class="loading loading-spinner loading-sm"></span></div>';
    modalAtualizarRnc.showModal();

    fetch(rncsByPnUrl + '?bqr=' + encodeURIComponent(currentAtualBqrItem.bqr))
      .then(function (response) { return response.json(); })
      .then(function (payload) {
        if (!payload.ok) {
          listEl.innerHTML = '<p class="text-center py-4 text-error">' + escHtml(payload.error || 'Erro') + '</p>';
          return;
        }
        renderAtualizarRncList(payload.rncs || [], payload.qtd_bqr);
      })
      .catch(function (error) {
        listEl.innerHTML = '<p class="text-center py-4 text-error">Erro de rede: ' + escHtml(String(error)) + '</p>';
      });
  }

  function updateTSortIcons() {
    tSortHeaders.forEach(function (header) {
      const icon = header.querySelector('.sort-icon');
      if (!icon) return;

      if (header.dataset.sortKey === tSortKey) {
        icon.textContent = tSortDir === 'asc' ? ' ▲' : ' ▼';
        icon.classList.remove('opacity-0');
        icon.classList.add('opacity-60');
      } else {
        icon.textContent = '⇅';
        icon.classList.add('opacity-0');
        icon.classList.remove('opacity-60');
      }
    });
  }

  function renderPage() {
    const total = filteredItems.length;
    const totalPages = Math.max(1, Math.ceil(total / T_PAGE_SIZE));
    const start = (tPage - 1) * T_PAGE_SIZE;
    const pageItems = filteredItems.slice(start, start + T_PAGE_SIZE);

    if (tPage > totalPages) tPage = totalPages;

    if (!pageItems.length) {
      tbody.innerHTML = '<tr><td colspan="13" class="text-center py-8 opacity-50">'
        + '<i class="bi bi-inbox text-2xl block mb-1"></i>Nenhum BQR Nacional encontrado.</td></tr>';
      countEl.textContent = '';
    } else {
      countEl.textContent = total + ' registro' + (total !== 1 ? 's' : '');
      tbody.innerHTML = pageItems.map(function (item) {
        const bqr = escHtml(item.bqr);
        return '<tr>'
          + '<td><button type="button" class="btn btn-ghost btn-xs action-icon-btn" data-bqr="' + bqr + '" title="Ações">'
          + '<i class="bi bi-clipboard text-base"></i></button></td>'
          + '<td class="font-mono text-xs">' + bqr + '</td>'
          + '<td>' + escHtml(item.data) + '</td>'
          + '<td class="font-mono text-xs">' + escHtml(item.part_number) + '</td>'
          + '<td>' + escHtml(item.part_name) + '</td>'
          + '<td class="text-right">' + escHtml(item.qtd) + '</td>'
          + '<td class="max-w-xs truncate" title="' + escHtml(item.descricao) + '">' + escHtml(item.descricao) + '</td>'
          + '<td>' + escHtml(item.marca) + '</td>'
          + '<td>' + escHtml(item.modo_falha) + '</td>'
          + '<td>' + escHtml(item.colaborador) + '</td>'
          + '<td>' + escHtml(item.triagem_nac) + '</td>'
          + '<td>' + escHtml(item.tipo) + '</td>'
            + '<td>' + renderStatusBadge(item) + '</td>'
          + '</tr>';
      }).join('');

      tbody.querySelectorAll('.action-icon-btn').forEach(function (button) {
        button.addEventListener('click', function (event) {
          event.stopPropagation();
          const item = pageItems.find(function (entry) { return entry.bqr === button.dataset.bqr; }) || null;
          if (activeIconBtn === button && !actionCard.classList.contains('hidden')) {
            closeActionCard();
          } else {
            openActionCard(button, item);
          }
        });
      });
    }

    if (firstPageButton) firstPageButton.disabled = tPage <= 1;
    if (prevPageButton) prevPageButton.disabled = tPage <= 1;
    if (nextPageButton) nextPageButton.disabled = tPage >= totalPages;
    if (lastPageButton) lastPageButton.disabled = tPage >= totalPages;

    if (pageLabel) {
      pageLabel.textContent = total > 0 ? ('Pág. ' + tPage + ' / ' + totalPages) : '';
    }
    if (pageInfo) {
      const rangeStart = total > 0 ? ((tPage - 1) * T_PAGE_SIZE + 1) : 0;
      const rangeEnd = Math.min(tPage * T_PAGE_SIZE, total);
      pageInfo.textContent = total > 0 ? (rangeStart + '–' + rangeEnd + ' de ' + total) : '';
    }
  }

  function applyFilters() {
    const query = searchInput.value.trim().toLowerCase();

    filteredItems = allItems.filter(function (item) {
      if (query && !T_KEYS.some(function (key) {
        return String(item[key] == null ? '' : item[key]).toLowerCase().includes(query);
      })) {
        return false;
      }
      return true;
    });

    if (tSortKey) {
      filteredItems.sort(function (a, b) {
        const av = String(a[tSortKey] == null ? '' : a[tSortKey]);
        const bv = String(b[tSortKey] == null ? '' : b[tSortKey]);
        return tSortDir === 'asc'
          ? av.localeCompare(bv, undefined, { numeric: true })
          : bv.localeCompare(av, undefined, { numeric: true });
      });
    }

    tPage = 1;
    renderPage();
  }

  async function loadData() {
    tbody.innerHTML = '<tr><td colspan="13" class="text-center py-8"><span class="loading loading-spinner loading-md"></span></td></tr>';
    countEl.textContent = '';
    closeActionCard();

    try {
      const response = await fetch(dataUrl);
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const payload = await response.json();
      allItems = payload.items || [];
      applyFilters();
    } catch (error) {
      tbody.innerHTML = '<tr><td colspan="13" class="text-center py-6 text-error">'
        + '<i class="bi bi-exclamation-circle me-1"></i>Erro ao carregar dados: ' + String(error) + '</td></tr>';
    }
  }

  document.addEventListener('click', function (event) {
    const clickedActiveButton = activeIconBtn && activeIconBtn.contains(event.target);
    if (!actionCard.contains(event.target) && event.target !== activeIconBtn && !clickedActiveButton) {
      closeActionCard();
    }
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
      closeActionCard();
    }
  });

  if (abrirRncButton) {
    abrirRncButton.addEventListener('click', function () {
      closeActionCard(false);
      openRncModal();
    });
  }
  if (atualizarRncButton) {
    atualizarRncButton.addEventListener('click', function () {
      closeActionCard(false);
      openAtualizarRncModal();
    });
  }
  if (alertaQualidadeButton) {
    alertaQualidadeButton.addEventListener('click', closeActionCard);
  }

  if (rncCancelButton && modalAbrirRnc) {
    rncCancelButton.addEventListener('click', function () {
      modalAbrirRnc.close();
    });
  }

  if (rncSaveButton) {
    rncSaveButton.addEventListener('click', async function () {
      const defeitoInput = document.getElementById('rnc-defeito-input');
      const errEl = document.getElementById('rnc-save-error');
      const defeito = defeitoInput ? defeitoInput.value.trim() : '';
      const button = this;

      if (!currentBqrItem || !errEl) return;

      if (!defeito) {
        errEl.textContent = 'Informe o defeito antes de salvar.';
        errEl.classList.remove('hidden');
        return;
      }

      errEl.classList.add('hidden');
      button.disabled = true;
      button.innerHTML = '<span class="loading loading-spinner loading-sm"></span> Salvando…';

      try {
        const response = await fetch(openRncUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ bqr: currentBqrItem.bqr, defeito: defeito }),
        });
        const payload = await response.json();
        if (payload.ok) {
          modalAbrirRnc.close();
          showToast('RNC aberto: ' + payload.rnc_aq);
          loadData();
        } else {
          errEl.textContent = payload.error || 'Erro ao salvar RNC.';
          errEl.classList.remove('hidden');
        }
      } catch (error) {
        errEl.textContent = 'Erro de rede: ' + error;
        errEl.classList.remove('hidden');
      } finally {
        button.disabled = false;
        button.innerHTML = '<i class="bi bi-check2-circle me-1"></i> Salvar RNC';
      }
    });
  }

  if (atualizarBackButton) {
    atualizarBackButton.addEventListener('click', function () {
      if (atualStep2) atualStep2.classList.add('hidden');
      if (atualStep1) atualStep1.classList.remove('hidden');
    });
  }

  if (atualizarCancelButton && modalAtualizarRnc) {
    atualizarCancelButton.addEventListener('click', function () {
      modalAtualizarRnc.close();
    });
  }

  if (atualizarSaveButton) {
    atualizarSaveButton.addEventListener('click', async function () {
      const errEl = document.getElementById('atualizar-save-error');
      const button = this;

      if (!currentAtualBqrItem || !selectedAtualizarRnc || !errEl) return;

      errEl.classList.add('hidden');
      button.disabled = true;
      button.innerHTML = '<span class="loading loading-spinner loading-sm"></span> Salvando…';

      try {
        const response = await fetch(updateRncUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ bqr: currentAtualBqrItem.bqr, rnc_aq: selectedAtualizarRnc.rnc_aq }),
        });
        const payload = await response.json();
        if (payload.ok) {
          modalAtualizarRnc.close();
          showToast('RNC atualizada: ' + payload.rnc_aq);
          loadData();
        } else {
          errEl.textContent = payload.error || 'Erro ao atualizar RNC.';
          errEl.classList.remove('hidden');
        }
      } catch (error) {
        errEl.textContent = 'Erro de rede: ' + error;
        errEl.classList.remove('hidden');
      } finally {
        button.disabled = false;
        button.innerHTML = '<i class="bi bi-check2-circle me-1"></i> Confirmar';
      }
    });
  }

  tSortHeaders.forEach(function (header) {
    header.addEventListener('click', function () {
      const key = header.dataset.sortKey;
      if (tSortKey === key) {
        tSortDir = tSortDir === 'asc' ? 'desc' : 'asc';
      } else {
        tSortKey = key;
        tSortDir = 'asc';
      }
      updateTSortIcons();
      applyFilters();
    });
  });

  searchInput.addEventListener('input', applyFilters);
  if (firstPageButton) {
    firstPageButton.addEventListener('click', function () {
      tPage = 1;
      renderPage();
    });
  }
  if (prevPageButton) {
    prevPageButton.addEventListener('click', function () {
      if (tPage > 1) {
        tPage -= 1;
        renderPage();
      }
    });
  }
  if (nextPageButton) {
    nextPageButton.addEventListener('click', function () {
      const totalPages = Math.max(1, Math.ceil(filteredItems.length / T_PAGE_SIZE));
      if (tPage < totalPages) {
        tPage += 1;
        renderPage();
      }
    });
  }
  if (lastPageButton) {
    lastPageButton.addEventListener('click', function () {
      tPage = Math.max(1, Math.ceil(filteredItems.length / T_PAGE_SIZE));
      renderPage();
    });
  }
  if (refreshButton) {
    refreshButton.addEventListener('click', loadData);
  }

  loadData();
})();