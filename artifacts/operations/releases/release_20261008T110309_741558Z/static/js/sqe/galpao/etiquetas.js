(function () {
  const root = document.getElementById('sqe-galpao-etiquetas-root');
  if (!root) return;

  const idsUrl = root.dataset.idsUrl;
  const printUrl = root.dataset.printUrl;
  const exportUrl = root.dataset.exportUrl;

  const searchInput = document.getElementById('etiquetas-search');
  const sourceSelect = document.getElementById('etiquetas-source');
  const pageSizeSelect = document.getElementById('etiquetas-page-size');
  const totalLabel = document.getElementById('etiquetas-total');
  const pageLabel = document.getElementById('etiquetas-page-label');
  const tbody = document.getElementById('etiquetas-body');
  const firstBtn = document.getElementById('etiquetas-first');
  const prevBtn = document.getElementById('etiquetas-prev');
  const nextBtn = document.getElementById('etiquetas-next');
  const lastBtn = document.getElementById('etiquetas-last');
  const feedback = document.getElementById('etiquetas-feedback');
  const preview = document.getElementById('etiquetas-preview');
  const printBtn = document.getElementById('etiquetas-print-btn');
  const printCard = document.getElementById('etiquetas-print-card');
  const docViewer = document.getElementById('etiquetas-doc-viewer');
  const printNowBtn = document.getElementById('etiquetas-print-now-btn');
  const exportBtn = document.getElementById('etiquetas-export-btn');

  let page = 1;
  let perPage = parseInt(pageSizeSelect?.value || '20', 10);
  let pages = 1;
  let total = 0;
  let currentItems = [];
  let selectedItem = null;
  let searchTimer = null;
  let currentPdfUrl = '';

  function safeText(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function emptyText(value) {
    const text = String(value == null ? '' : value).trim();
    return text || '—';
  }

  function formatNumber(value) {
    try {
      return new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
    } catch (_error) {
      return String(value || 0);
    }
  }

  function setFeedback(message, type) {
    if (!feedback) return;
    if (!message) {
      feedback.className = 'etiquetas-feedback hidden alert mt-4';
      feedback.textContent = '';
      return;
    }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    feedback.className = `etiquetas-feedback alert ${alertType} mt-4`;
    feedback.textContent = message;
  }

  function updatePagination() {
    if (totalLabel) totalLabel.textContent = `${formatNumber(total)} item(ns)`;
    if (pageLabel) pageLabel.textContent = `${page} / ${pages}`;
    if (firstBtn) firstBtn.disabled = page <= 1;
    if (prevBtn) prevBtn.disabled = page <= 1;
    if (nextBtn) nextBtn.disabled = page >= pages;
    if (lastBtn) lastBtn.disabled = page >= pages;
  }

  function hidePrintCard() {
    if (!printCard) return;
    printCard.classList.add('hidden');
    if (docViewer) docViewer.src = 'about:blank';
    if (currentPdfUrl) {
      try {
        window.URL.revokeObjectURL(currentPdfUrl);
      } catch (_error) {
        // Ignorar erro de revoke.
      }
      currentPdfUrl = '';
    }
  }

  function parseFilenameFromHeader(contentDisposition) {
    if (!contentDisposition) return '';
    const utfMatch = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition);
    if (utfMatch && utfMatch[1]) {
      try {
        return decodeURIComponent(utfMatch[1]);
      } catch (_error) {
        return utfMatch[1];
      }
    }
    const plainMatch = /filename="?([^";]+)"?/i.exec(contentDisposition);
    if (plainMatch && plainMatch[1]) return plainMatch[1];
    return '';
  }

  function renderPreview() {
    if (!preview) return;
    if (!selectedItem) {
      preview.innerHTML = '<div>Nenhum ID selecionado.</div>';
      if (printBtn) printBtn.disabled = true;
      hidePrintCard();
      return;
    }
    preview.innerHTML = `
      <div><span class="font-semibold">Origem:</span> ${safeText(emptyText(selectedItem.source_system))}</div>
      <div><span class="font-semibold">ID:</span> ${safeText(emptyText(selectedItem.source_id))}</div>
      <div><span class="font-semibold">BQR:</span> ${safeText(emptyText(selectedItem.bqr))}</div>
      <div><span class="font-semibold">Tipo:</span> ${safeText(emptyText(selectedItem.tipo_id))}</div>
      <div><span class="font-semibold">Part Number:</span> ${safeText(emptyText(selectedItem.part_number))}</div>
      <div><span class="font-semibold">Part Name:</span> ${safeText(emptyText(selectedItem.part_name))}</div>
      <div><span class="font-semibold">Modelo:</span> ${safeText(emptyText(selectedItem.modelo))}</div>
      <div><span class="font-semibold">Predio:</span> ${safeText(emptyText(selectedItem.predio))}</div>
      <div><span class="font-semibold">QTD:</span> ${safeText(emptyText(selectedItem.qtde))}</div>
      <div><span class="font-semibold">Data:</span> ${safeText(emptyText(selectedItem.data))}</div>
      <div><span class="font-semibold">Colaborador:</span> ${safeText(emptyText(selectedItem.colaborador))}</div>
      <div><span class="font-semibold">Grupo Falha:</span> ${safeText(emptyText(selectedItem.grupo_falha))}</div>
      <div><span class="font-semibold">Modo Falha:</span> ${safeText(emptyText(selectedItem.modo_falha))}</div>
      <div><span class="font-semibold">Marca:</span> ${safeText(emptyText(selectedItem.marca))}</div>
    `;
    if (printBtn) printBtn.disabled = false;
  }

  function renderRows(items) {
    currentItems = items;
    if (!tbody) return;

    if (!items.length) {
      tbody.innerHTML = '<tr><td colspan="12" class="text-center py-10 text-base-content/55">Nenhum ID disponivel para etiqueta.</td></tr>';
      return;
    }

    tbody.innerHTML = items.map((item) => {
      const isSelected = selectedItem && selectedItem.selection_key === item.selection_key;
      return `
        <tr class="hover etiquetas-row-selectable ${isSelected ? 'is-selected' : ''}" data-selection-key="${safeText(item.selection_key)}">
          <td>${safeText(emptyText(item.source_system))}</td>
          <td class="font-mono font-semibold">${safeText(emptyText(item.source_id))}</td>
          <td>${safeText(emptyText(item.bqr))}</td>
          <td>${safeText(emptyText(item.tipo_id))}</td>
          <td class="font-mono text-xs">${safeText(emptyText(item.part_number))}</td>
          <td class="max-w-[260px] truncate" title="${safeText(item.part_name || '')}">${safeText(emptyText(item.part_name))}</td>
          <td class="max-w-[180px] truncate" title="${safeText(item.modelo || '')}">${safeText(emptyText(item.modelo))}</td>
          <td>${safeText(emptyText(item.predio))}</td>
          <td>${safeText(emptyText(item.qtde))}</td>
          <td>${safeText(emptyText(item.data))}</td>
          <td>${safeText(emptyText(item.marca))}</td>
          <td class="max-w-[180px] truncate" title="${safeText(item.colaborador || '')}">${safeText(emptyText(item.colaborador))}</td>
        </tr>
      `;
    }).join('');
  }

  async function loadItems() {
    const q = (searchInput?.value || '').trim();
    const source = sourceSelect?.value || '';
    const url = new URL(idsUrl, window.location.origin);
    url.searchParams.set('page', String(page));
    url.searchParams.set('per_page', String(perPage));
    if (q) url.searchParams.set('q', q);
    if (source) url.searchParams.set('source', source);

    tbody.innerHTML = '<tr><td colspan="12" class="text-center py-10 text-base-content/55">Carregando IDs...</td></tr>';
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar IDs.');
      }

      total = Number(payload.total || 0);
      pages = Number(payload.pages || 1);
      renderRows(payload.items || []);

      if (selectedItem) {
        const updatedSelected = (payload.items || []).find((item) => item.selection_key === selectedItem.selection_key);
        if (updatedSelected) {
          selectedItem = updatedSelected;
        } else {
          selectedItem = null;
          hidePrintCard();
        }
      }

      updatePagination();
      renderPreview();
    } catch (error) {
      tbody.innerHTML = '<tr><td colspan="12" class="text-center py-10 text-error">Falha ao carregar IDs.</td></tr>';
      setFeedback(error.message || 'Falha ao carregar IDs.', 'error');
    }
  }

  async function exportAllEtiquetas() {
    if (!exportUrl) {
      setFeedback('URL de exportacao nao configurada.', 'error');
      return;
    }

    const q = (searchInput?.value || '').trim();
    const source = sourceSelect?.value || '';
    const url = new URL(exportUrl, window.location.origin);
    if (q) url.searchParams.set('q', q);
    if (source) url.searchParams.set('source', source);

    if (exportBtn) {
      exportBtn.disabled = true;
      exportBtn.textContent = 'Gerando XLSX...';
    }
    setFeedback('', 'info');

    try {
      const response = await fetch(url.toString(), {
        method: 'GET',
        headers: { Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/json' },
      });

      const contentType = String(response.headers.get('content-type') || '').toLowerCase();
      if (!response.ok || contentType.includes('application/json')) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.error || 'Falha ao exportar etiquetas.');
      }

      const xlsxBlob = await response.blob();
      if (!xlsxBlob || !xlsxBlob.size) {
        throw new Error('Arquivo XLSX vazio.');
      }

      const headerName = parseFilenameFromHeader(response.headers.get('content-disposition') || '');
      const filename = headerName || 'Etiquetas_todos_itens.xlsx';
      const downloadUrl = window.URL.createObjectURL(xlsxBlob);

      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => {
        try {
          window.URL.revokeObjectURL(downloadUrl);
        } catch (_error) {
          // Ignorar erro de revoke.
        }
      }, 1500);

      setFeedback('Arquivo XLSX gerado com sucesso.', 'success');
    } catch (error) {
      setFeedback(error.message || 'Falha ao exportar etiquetas.', 'error');
    } finally {
      if (exportBtn) {
        exportBtn.disabled = false;
        exportBtn.textContent = 'Baixar tudo (XLSX)';
      }
    }
  }

  async function printEtiqueta() {
    if (!selectedItem) {
      setFeedback('Selecione um ID antes de gerar a etiqueta.', 'error');
      return;
    }

    printBtn.disabled = true;
    setFeedback('', 'info');

    try {
      const response = await fetch(printUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/vnd.ms-excel.sheet.macroEnabled.12, application/json',
        },
        body: JSON.stringify({ selection_key: selectedItem.selection_key }),
      });

      const contentType = String(response.headers.get('content-type') || '').toLowerCase();
      if (!response.ok || contentType.includes('application/json')) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.error || 'Falha ao gerar arquivo da etiqueta.');
      }

      const xlsmBlob = await response.blob();
      if (!xlsmBlob || !xlsmBlob.size) {
        throw new Error('Arquivo de etiqueta vazio.');
      }

      const headerName = parseFilenameFromHeader(response.headers.get('content-disposition') || '');
      const fallbackName = `EtiquetaG6_${String(selectedItem.bqr || selectedItem.source_id || 'ID').replace(/[^A-Za-z0-9._-]+/g, '_')}.xlsm`;
      const filename = headerName || fallbackName;

      const downloadUrl = window.URL.createObjectURL(xlsmBlob);

      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => {
        try {
          window.URL.revokeObjectURL(downloadUrl);
        } catch (_error) {
          // Ignorar erro de revoke.
        }
      }, 1500);

      hidePrintCard();
      setFeedback('Etiqueta gerada com sucesso.', 'success');
    } catch (error) {
      setFeedback(error.message || 'Falha ao gerar etiqueta.', 'error');
    } finally {
      printBtn.disabled = !selectedItem;
    }
  }

  function printNow() {
    if (!currentPdfUrl || !docViewer) {
      setFeedback('Carregue a visualizacao do arquivo antes de imprimir.', 'error');
      return;
    }

    let cleaned = false;
    const cleanupAfterPrint = () => {
      if (cleaned) return;
      cleaned = true;
      hidePrintCard();
      setFeedback('Impressao enviada. PDF de preview removido.', 'info');
    };

    try {
      if (docViewer.contentWindow) {
        if (typeof docViewer.contentWindow.addEventListener === 'function') {
          docViewer.contentWindow.addEventListener('afterprint', cleanupAfterPrint, { once: true });
        }
        docViewer.contentWindow.focus();
        docViewer.contentWindow.print();
        // Fallback para visualizadores que nao disparam afterprint.
        window.setTimeout(cleanupAfterPrint, 8000);
        return;
      }
    } catch (_error) {
      // Fallback abaixo.
    }
    window.open(currentPdfUrl, '_blank', 'noopener');
    window.setTimeout(cleanupAfterPrint, 8000);
  }

  tbody?.addEventListener('click', (event) => {
    const row = event.target.closest('tr[data-selection-key]');
    if (!row) return;
    const key = row.dataset.selectionKey || '';
    selectedItem = currentItems.find((item) => item.selection_key === key) || null;
    renderRows(currentItems);
    renderPreview();
    hidePrintCard();
    setFeedback('', 'info');
  });

  printBtn?.addEventListener('click', printEtiqueta);
  printNowBtn?.addEventListener('click', printNow);
  exportBtn?.addEventListener('click', exportAllEtiquetas);

  searchInput?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      page = 1;
      loadItems();
    }, 220);
  });

  sourceSelect?.addEventListener('change', () => {
    page = 1;
    loadItems();
  });

  pageSizeSelect?.addEventListener('change', () => {
    perPage = parseInt(pageSizeSelect.value || '20', 10);
    page = 1;
    loadItems();
  });

  firstBtn?.addEventListener('click', () => {
    if (page <= 1) return;
    page = 1;
    loadItems();
  });

  prevBtn?.addEventListener('click', () => {
    if (page <= 1) return;
    page -= 1;
    loadItems();
  });

  nextBtn?.addEventListener('click', () => {
    if (page >= pages) return;
    page += 1;
    loadItems();
  });

  lastBtn?.addEventListener('click', () => {
    if (page >= pages) return;
    page = pages;
    loadItems();
  });

  window.addEventListener('beforeunload', () => {
    hidePrintCard();
  });

  renderPreview();
  hidePrintCard();
  loadItems();
})();
