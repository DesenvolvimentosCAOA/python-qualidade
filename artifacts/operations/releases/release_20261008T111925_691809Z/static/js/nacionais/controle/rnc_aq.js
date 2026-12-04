(function () {
  'use strict';

  const meta = document.getElementById('rnc-meta');
  if (!meta) return;

  const COLS = [
    'rnc_aq', 'bqr', 'data', 'modelo', 'fornecedor', 'part_number', 'part_name',
    'descricao', 'colaborador', 'origem', 'modo_falha', 'qtd', 'marca'
  ];

  const listUrl = meta.dataset.listUrl || '/nacionais/controle/rnc-aq/data';
  const importUrl = meta.dataset.importUrl || '/nacionais/controle/rnc-aq/import';
  const deleteAllUrl = meta.dataset.deleteAllUrl || '/nacionais/controle/rnc-aq/delete-all';
  const isAdmin = meta.dataset.isAdmin === 'true';

  const tbody = document.getElementById('rnc-aq-tbody');
  const searchInput = document.getElementById('rnc-search');
  const perPageSel = document.getElementById('rnc-per-page');
  const countEl = document.getElementById('rnc-count');
  const importStatus = document.getElementById('import-status');
  const btnFerramentas = document.getElementById('btn-ferramentas');
  const ferramentasCard = document.getElementById('ferramentas-card');
  const refreshButton = document.getElementById('rnc-refresh');
  const firstPageButton = document.getElementById('pg-first');
  const prevPageButton = document.getElementById('pg-prev');
  const nextPageButton = document.getElementById('pg-next');
  const lastPageButton = document.getElementById('pg-last');
  const pageInfo = document.getElementById('rnc-page-info');
  const pageLabel = document.getElementById('pg-label');
  const sortHeaders = Array.from(document.querySelectorAll('th[data-sort-key]'));

  if (!tbody) return;

  let currentPage = 1;
  let totalPages = 1;
  let searchTimer = null;
  let currentSortBy = '';
  let currentSortDir = 'desc';

  function showStatus(message, isError) {
    if (!importStatus) return;

    importStatus.textContent = message;
    importStatus.className = 'alert mb-4 ' + (isError ? 'alert-error' : 'alert-success');
    importStatus.classList.remove('hidden');
    window.setTimeout(function () {
      importStatus.classList.add('hidden');
    }, 6000);
  }

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function defaultSortDirection(sortBy) {
    return sortBy === 'data' || sortBy === 'qtd' ? 'desc' : 'asc';
  }

  function formatDateDisplay(value) {
    const text = String(value == null ? '' : value).trim();
    if (!text) return '';

    const isoMatch = text.match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?$/);
    if (isoMatch) {
      return isoMatch[3] + '/' + isoMatch[2] + '/' + isoMatch[1];
    }

    const brMatch = text.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (brMatch) {
      return text;
    }

    return text;
  }

  function formatCellValue(column, value) {
    if (column === 'data') {
      return formatDateDisplay(value);
    }
    return value;
  }

  function updateSortIcons() {
    sortHeaders.forEach(function (header) {
      const icon = header.querySelector('.sort-icon');
      if (!icon) return;

      if (header.dataset.sortKey === currentSortBy) {
        icon.textContent = currentSortDir === 'asc' ? '▲' : '▼';
        icon.classList.remove('opacity-40');
        icon.classList.add('opacity-80');
      } else {
        icon.textContent = '⇅';
        icon.classList.remove('opacity-80');
        icon.classList.add('opacity-40');
      }
    });
  }

  function renderRows(items) {
    if (!Array.isArray(items) || !items.length) {
      tbody.innerHTML = '<tr><td colspan="13" class="text-center py-8 opacity-50">'
        + '<i class="bi bi-inbox text-2xl block mb-1"></i>Nenhum registro encontrado.</td></tr>';
      return;
    }

    tbody.innerHTML = items.map(function (item) {
      return '<tr>' + COLS.map(function (column) {
        const cellClass = column === 'qtd' ? 'whitespace-nowrap text-right' : 'whitespace-nowrap';
        return '<td class="' + cellClass + '">' + esc(formatCellValue(column, item[column])) + '</td>';
      }).join('') + '</tr>';
    }).join('');
  }

  function updatePagination(data) {
    const total = Number(data.total || 0);
    const page = Number(data.page || 1);
    const start = Number(data.start || 0);
    const end = Number(data.end || 0);

    totalPages = Number(data.total_pages || 1);

    if (countEl) {
      countEl.textContent = total > 0
        ? (start + '\u2013' + end + ' de ' + total + ' registro' + (total !== 1 ? 's' : ''))
        : '0 registros';
    }
    if (pageInfo) {
      pageInfo.textContent = total > 0 ? ('P\u00e1g. ' + page + ' / ' + totalPages) : '';
    }
    if (pageLabel) {
      pageLabel.textContent = total > 0 ? (page + ' / ' + totalPages) : '';
    }
    if (firstPageButton) firstPageButton.disabled = page <= 1;
    if (prevPageButton) prevPageButton.disabled = page <= 1;
    if (nextPageButton) nextPageButton.disabled = page >= totalPages;
    if (lastPageButton) lastPageButton.disabled = page >= totalPages;
  }

  async function loadData(options) {
    if (options && options.resetPage) currentPage = 1;

    tbody.innerHTML = '<tr><td colspan="13" class="text-center py-8"><span class="loading loading-spinner loading-md"></span></td></tr>';
    if (countEl) countEl.textContent = '';

    try {
      const url = new URL(listUrl, window.location.origin);
      const query = searchInput ? searchInput.value.trim() : '';
      if (query) url.searchParams.set('q', query);
      url.searchParams.set('page', String(currentPage));
      url.searchParams.set('per_page', String(perPageSel ? perPageSel.value : 25));
      if (currentSortBy) {
        url.searchParams.set('sort_by', currentSortBy);
        url.searchParams.set('sort_dir', currentSortDir);
      }

      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error('HTTP ' + response.status);

      const payload = await response.json();
      if (!payload.ok) throw new Error(payload.error || 'Erro ao carregar dados');

      currentSortBy = String(payload.sort_by || currentSortBy || '');
      currentSortDir = String(payload.sort_dir || (currentSortBy ? currentSortDir : 'desc'));

      renderRows(payload.items || []);
      updatePagination(payload);
      updateSortIcons();
    } catch (error) {
      tbody.innerHTML = '<tr><td colspan="13" class="text-center py-6 text-error">'
        + '<i class="bi bi-exclamation-circle me-1"></i>Erro: ' + esc(String(error)) + '</td></tr>';
    }
  }

  if (btnFerramentas && ferramentasCard) {
    btnFerramentas.addEventListener('click', function (event) {
      event.stopPropagation();
      ferramentasCard.classList.toggle('hidden');
    });

    ferramentasCard.addEventListener('click', function (event) {
      event.stopPropagation();
    });

    document.addEventListener('click', function () {
      ferramentasCard.classList.add('hidden');
    });
  }

  if (searchInput) {
    searchInput.addEventListener('input', function () {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(function () {
        loadData({ resetPage: true });
      }, 350);
    });
  }

  if (perPageSel) {
    perPageSel.addEventListener('change', function () {
      loadData({ resetPage: true });
    });
  }
  if (refreshButton) {
    refreshButton.addEventListener('click', function () {
      loadData();
    });
  }
  if (firstPageButton) {
    firstPageButton.addEventListener('click', function () {
      currentPage = 1;
      loadData();
    });
  }
  if (prevPageButton) {
    prevPageButton.addEventListener('click', function () {
      if (currentPage > 1) {
        currentPage -= 1;
        loadData();
      }
    });
  }
  if (nextPageButton) {
    nextPageButton.addEventListener('click', function () {
      if (currentPage < totalPages) {
        currentPage += 1;
        loadData();
      }
    });
  }
  if (lastPageButton) {
    lastPageButton.addEventListener('click', function () {
      currentPage = totalPages;
      loadData();
    });
  }

  sortHeaders.forEach(function (header) {
    header.addEventListener('click', function () {
      const key = header.dataset.sortKey || '';
      if (!key) return;

      if (currentSortBy === key) {
        currentSortDir = currentSortDir === 'asc' ? 'desc' : 'asc';
      } else {
        currentSortBy = key;
        currentSortDir = defaultSortDirection(key);
      }

      currentPage = 1;
      updateSortIcons();
      loadData();
    });
  });

  if (isAdmin) {
    const importInput = document.getElementById('import-file-input');
    const importButton = document.getElementById('btn-import-rnc');
    const deleteAllButton = document.getElementById('btn-delete-all');
    const confirmDeleteButton = document.getElementById('btn-confirm-delete');
    const cancelDeleteButton = document.getElementById('btn-cancel-delete');
    const deleteModal = document.getElementById('modal-delete-all');

    if (importButton && importInput) {
      importButton.addEventListener('click', function () {
        importInput.click();
      });
    }

    if (importInput) {
      importInput.addEventListener('change', async function () {
        const file = importInput.files && importInput.files[0];
        if (!file) return;

        importInput.value = '';

        const formData = new FormData();
        formData.append('file', file);

        try {
          const response = await fetch(importUrl, { method: 'POST', body: formData });
          const payload = await response.json();
          if (payload.ok) {
            showStatus('Importa\u00e7\u00e3o conclu\u00edda \u2014 ' + payload.inserted + ' linha(s) inserida(s).', false);
            loadData({ resetPage: true });
          } else {
            showStatus('Erro: ' + (payload.error || 'falha desconhecida'), true);
          }
        } catch (error) {
          showStatus('Erro de rede: ' + error, true);
        }
      });
    }

    if (deleteAllButton && deleteModal && typeof deleteModal.showModal === 'function') {
      deleteAllButton.addEventListener('click', function () {
        deleteModal.showModal();
      });
    }

    if (cancelDeleteButton && deleteModal) {
      cancelDeleteButton.addEventListener('click', function () {
        deleteModal.close();
      });
    }

    if (confirmDeleteButton && deleteModal) {
      confirmDeleteButton.addEventListener('click', async function () {
        deleteModal.close();
        try {
          const response = await fetch(deleteAllUrl, { method: 'POST' });
          const payload = await response.json();
          if (payload.ok) {
            showStatus('Registros apagados: ' + payload.deleted, false);
            loadData({ resetPage: true });
          } else {
            showStatus('Erro ao apagar: ' + (payload.error || ''), true);
          }
        } catch (error) {
          showStatus('Erro de rede: ' + error, true);
        }
      });
    }
  }

  updateSortIcons();
  loadData();
})();