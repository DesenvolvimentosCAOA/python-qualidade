(function () {
  'use strict';

  const meta = document.getElementById('controle-rncs-meta');
  const modal = document.getElementById('rnc-detail-modal');
  if (!meta || !modal) return;

  const detailUrl = meta.dataset.detailUrl || '';
  const rncAqUrl = meta.dataset.rncAqUrl || '';
  const evidenceZipUrl = meta.dataset.evidenceZipUrl || '';
  const evidenceZipAllUrl = meta.dataset.evidenceZipAllUrl || '';
  const loadingEl = document.getElementById('rnc-detail-loading');
  const errorEl = document.getElementById('rnc-detail-error');
  const errorTextEl = document.getElementById('rnc-detail-error-text');
  const contentEl = document.getElementById('rnc-detail-content');
  const titleEl = document.getElementById('rnc-detail-title');
  const subtitleEl = document.getElementById('rnc-detail-subtitle');
  const fornecedorEl = document.getElementById('rnc-detail-fornecedor');
  const partNumberEl = document.getElementById('rnc-detail-part-number');
  const qtdTotalEl = document.getElementById('rnc-detail-qtd-total');
  const createdAtEl = document.getElementById('rnc-detail-created-at');
  const defeitoEl = document.getElementById('rnc-detail-defeito');
  const itemsEl = document.getElementById('rnc-detail-items');
  const openPageEl = document.getElementById('rnc-detail-open-page');
  const downloadAllBtn = document.getElementById('rnc-detail-download-all');
  const toastEl = document.getElementById('rnc-toast');
  const toastAlertEl = document.getElementById('rnc-toast-alert');
  const toastMessageEl = document.getElementById('rnc-toast-msg');
  const rowElements = Array.from(document.querySelectorAll('[data-rnc-row]'));
  let toastTimer = null;

  if (!detailUrl || !rowElements.length) return;

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatDateDisplay(value) {
    const text = String(value == null ? '' : value).trim();
    if (!text) return '-';

    const isoMatch = text.match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?$/);
    if (isoMatch) return isoMatch[3] + '/' + isoMatch[2] + '/' + isoMatch[1];
    const brMatch = text.match(/^(\d{2})\/(\d{2})\/(\d{4})(?:[ T].*)?$/);
    if (brMatch) return brMatch[1] + '/' + brMatch[2] + '/' + brMatch[3];
    return text;
  }

  function showToast(message, kind) {
    if (!toastEl || !toastMessageEl || !toastAlertEl) return;
    toastMessageEl.textContent = message || '';
    toastAlertEl.className = 'alert shadow-lg ' + (kind === 'error' ? 'alert-error' : 'alert-warning');
    toastEl.classList.remove('hidden');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () {
      toastEl.classList.add('hidden');
    }, 3200);
  }

  function getDownloadName(response, fallback) {
    const header = String(response.headers.get('content-disposition') || '');
    const utf8Match = header.match(/filename\*=UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
      try {
        return decodeURIComponent(utf8Match[1]);
      } catch (_error) {
        return utf8Match[1];
      }
    }
    const plainMatch = header.match(/filename="?([^";]+)"?/i);
    if (plainMatch && plainMatch[1]) return plainMatch[1];
    return fallback;
  }

  async function triggerZipDownload(url, fallbackName) {
    const response = await fetch(url, { headers: { Accept: 'application/zip, application/json' } });
    const contentType = String(response.headers.get('content-type') || '').toLowerCase();
    if (!response.ok) {
      let message = 'Evidências não Encontradas';
      if (contentType.indexOf('application/json') >= 0) {
        try {
          const payload = await response.json();
          message = String((payload && payload.error) || message);
        } catch (_error) {
          message = 'Evidências não Encontradas';
        }
      }
      throw new Error(message);
    }

    const blob = await response.blob();
    const downloadName = getDownloadName(response, fallbackName);
    const blobUrl = window.URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = blobUrl;
    anchor.download = downloadName;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(function () {
      window.URL.revokeObjectURL(blobUrl);
    }, 1000);
  }

  function downloadEvidenceForBqr(bqr) {
    if (!evidenceZipUrl || !bqr) {
      showToast('Evidências não Encontradas', 'error');
      return;
    }
    const url = new URL(evidenceZipUrl, window.location.origin);
    url.searchParams.set('bqr', bqr);
    triggerZipDownload(url.toString(), 'evidencias.zip').catch(function (error) {
      showToast(String(error && error.message ? error.message : 'Evidências não Encontradas'), 'error');
    });
  }

  function downloadAllEvidenceForRnc(rnc) {
    if (!evidenceZipAllUrl || !rnc) {
      showToast('Evidências não Encontradas', 'error');
      return;
    }
    const url = new URL(evidenceZipAllUrl, window.location.origin);
    url.searchParams.set('rnc_aq', rnc);
    triggerZipDownload(url.toString(), 'rnc-evidencias.zip').catch(function (error) {
      showToast(String(error && error.message ? error.message : 'Evidências não Encontradas'), 'error');
    });
  }

  function setLoadingState() {
    loadingEl?.classList.remove('hidden');
    errorEl?.classList.add('hidden');
    contentEl?.classList.add('hidden');
    if (errorTextEl) errorTextEl.textContent = '';
    if (itemsEl) itemsEl.innerHTML = '';
    if (downloadAllBtn) {
      downloadAllBtn.disabled = true;
      downloadAllBtn.dataset.rnc = '';
    }
  }

  function setErrorState(message) {
    loadingEl?.classList.add('hidden');
    contentEl?.classList.add('hidden');
    errorEl?.classList.remove('hidden');
    if (errorTextEl) errorTextEl.textContent = message || 'Erro ao carregar detalhes.';
  }

  function renderItems(items) {
    if (!itemsEl) return;
    if (!Array.isArray(items) || !items.length) {
      itemsEl.innerHTML = '<tr><td colspan="12" class="text-center py-6 opacity-60">Nenhum registro detalhado vinculado.</td></tr>';
      return;
    }

    itemsEl.innerHTML = items.map(function (item) {
      const bqr = String(item.bqr || '').trim();
      const bqrCell = bqr
        ? '<div class="flex items-center gap-2"><button type="button" class="btn btn-ghost btn-xs btn-square" data-evidence-download data-bqr="' + esc(bqr) + '" title="Baixar ZIP das evidências"><i class="bi bi-download"></i></button><span class="font-mono whitespace-nowrap">' + esc(bqr) + '</span></div>'
        : '-';
      return '<tr>'
        + '<td class="whitespace-nowrap">' + bqrCell + '</td>'
        + '<td class="whitespace-nowrap">' + esc(formatDateDisplay(item.data)) + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.modelo || '-') + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.fornecedor || '-') + '</td>'
        + '<td class="font-mono whitespace-nowrap">' + esc(item.part_number || '-') + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.part_name || '-') + '</td>'
        + '<td>' + esc(item.descricao || '-') + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.colaborador || '-') + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.origem || '-') + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.modo_falha || '-') + '</td>'
        + '<td class="text-right whitespace-nowrap">' + esc(item.qtd || 0) + '</td>'
        + '<td class="whitespace-nowrap">' + esc(item.marca || '-') + '</td>'
        + '</tr>';
    }).join('');
  }

  function renderDetail(payload, rnc) {
    const summary = payload.summary || {};
    const items = payload.items || [];
    const rncValue = summary.rnc_aq || rnc;

    if (titleEl) titleEl.textContent = 'Detalhes da RNC';
    if (subtitleEl) subtitleEl.textContent = rncValue + ' · ' + String(payload.items_count || items.length || 0) + ' registro(s) vinculados na RNC/AQ.';
    if (fornecedorEl) fornecedorEl.textContent = summary.fornecedor || '-';
    if (partNumberEl) partNumberEl.textContent = summary.part_number || '-';
    if (qtdTotalEl) qtdTotalEl.textContent = String(summary.qtd_total || 0);
    if (createdAtEl) createdAtEl.textContent = formatDateDisplay(summary.created_at);
    if (defeitoEl) defeitoEl.textContent = summary.defeito || '-';
    if (openPageEl) openPageEl.href = rncAqUrl ? (rncAqUrl + '?q=' + encodeURIComponent(rncValue)) : '#';
    if (downloadAllBtn) {
      downloadAllBtn.disabled = !rncValue;
      downloadAllBtn.dataset.rnc = rncValue;
    }

    renderItems(items);
    loadingEl?.classList.add('hidden');
    errorEl?.classList.add('hidden');
    contentEl?.classList.remove('hidden');
  }

  async function openDetail(rnc) {
    if (!rnc || typeof modal.showModal !== 'function') return;

    setLoadingState();
    modal.showModal();

    try {
      const url = new URL(detailUrl, window.location.origin);
      url.searchParams.set('rnc_aq', rnc);
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar detalhe da RNC.');
      }
      renderDetail(payload, rnc);
    } catch (error) {
      setErrorState(String(error && error.message ? error.message : error));
    }
  }

  rowElements.forEach(function (row) {
    const rnc = row.dataset.rnc || '';
    if (!rnc) return;

    row.addEventListener('click', function () {
      openDetail(rnc);
    });

    row.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      openDetail(rnc);
    });
  });

  itemsEl?.addEventListener('click', function (event) {
    const button = event.target.closest('[data-evidence-download]');
    if (!button) return;
    event.preventDefault();
    const bqr = button.dataset.bqr || '';
    downloadEvidenceForBqr(bqr);
  });

  downloadAllBtn?.addEventListener('click', function () {
    const rnc = downloadAllBtn.dataset.rnc || '';
    downloadAllEvidenceForRnc(rnc);
  });
})();