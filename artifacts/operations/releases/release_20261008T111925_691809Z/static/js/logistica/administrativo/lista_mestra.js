document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('log-lista-mestra-root');
  if (!root) return;

  const isAdmin = root.dataset.isAdmin === 'true';
  const readOnly = root.dataset.readOnly === 'true';
  const dataUrl = root.dataset.dataUrl || '';
  const saveUrl = root.dataset.saveUrl || '';
  const deleteUrlTemplate = root.dataset.deleteUrlTemplate || '';
  const exportUrl = root.dataset.exportUrl || '';
  const importUrl = root.dataset.importUrl || '';
  const detailUrl = root.dataset.detailUrl || '';
  const dmsPreviewUrl = root.dataset.dmsPreviewUrl || '';
  const systemName = root.dataset.systemName || '';
  const kind = root.dataset.kind || '';
  const useImprovementFilters = root.dataset.useImprovementFilters === 'true';
  const defaultFilterYear = String(root.dataset.defaultFilterYear || new Date().getFullYear());
  const isNacionaisListagem = systemName === 'nacionais' && kind === 'reposicao';
  const isSqeList = systemName === 'sqe';
  const fields = JSON.parse(document.getElementById('log-lista-mestra-fields')?.textContent || '[]');
  const configuredTableFields = JSON.parse(document.getElementById('log-lista-mestra-table-fields')?.textContent || '[]');
  const brands = JSON.parse(document.getElementById('log-lista-mestra-brands')?.textContent || '[]');
  const head = document.getElementById('lm-table-head');
  const body = document.getElementById('lm-table-body');
  const tabs = document.getElementById('lm-brand-tabs');
  const searchInput = document.getElementById('lm-search-input');
  const searchClear = document.getElementById('lm-search-clear');
  const filterToggle = document.getElementById('lm-filter-toggle');
  const filterPanel = document.getElementById('lm-filter-panel');
  const filterField = document.getElementById('lm-filter-field');
  const filterValue = document.getElementById('lm-filter-value');
  const filterClear = document.getElementById('lm-filter-clear');
  const filterClose = document.getElementById('lm-filter-close');
  const filterBadge = document.getElementById('lm-filter-badge');
  const yearFilter = document.getElementById('lm-year-filter');
  const statusFilter = document.getElementById('lm-status-filter');
  const resultsCount = document.getElementById('lm-results-count');
  const pagination = document.getElementById('lm-pagination');
  const pageInfo = document.getElementById('lm-page-info');
  const pageCurrent = document.getElementById('lm-page-current');
  const pagePrev = document.getElementById('lm-page-prev');
  const pageNext = document.getElementById('lm-page-next');
  const pageSizeSelect = document.getElementById('lm-page-size');
  const btnExport = document.getElementById('lm-btn-export');
  const btnImport = document.getElementById('lm-btn-import');
  const btnRefresh = document.getElementById('lm-btn-refresh');
  const btnCopyBi = document.getElementById('lm-btn-copy-bi');
  const modal = document.getElementById('lm-modal');
  const modalTitle = document.getElementById('lm-modal-title');
  const modalSubtitle = document.getElementById('lm-modal-subtitle');
  const formGrid = document.getElementById('lm-form-grid');
  const btnSave = document.getElementById('lm-btn-save');
  const validationBox = document.getElementById('lm-form-validation');
  const validationText = document.getElementById('lm-form-validation-text');
  const detailModal = document.getElementById('lm-detail-modal');
  const detailTitle = document.getElementById('lm-detail-title');
  const detailSubtitle = document.getElementById('lm-detail-subtitle');
  const detailTabs = document.getElementById('lm-detail-tabs');
  const detailContent = document.getElementById('lm-detail-content');
  const detailEvidenceContent = document.getElementById('lm-detail-evidence-content');
  const detailResponseContent = document.getElementById('lm-detail-response-content');
  const importFile = document.getElementById('lm-import-file');
  const biUrl = root.dataset.biUrl || '';
  const biToken = root.dataset.biToken || '';

  let currentBrand = brands[0] || 'Chery';
  let editingItem = null;
  let items = [];
  let allItems = [];
  let dmsPreviewToken = 0;
  let currentDetailBqr = '';
  let currentDetailEvidenceLoaded = false;
  let currentDetailEvidenceLoading = false;
  let improvementYearInitialized = false;
  let currentPage = 1;
  let pageSize = Number(pageSizeSelect?.value || 50);
  let searchDebounceTimer = null;
  const sharedDisplayFields = [
    { key: 'grupo_falha', label: 'Grupo de Falha', type: 'text' },
    { key: 'lote', label: 'Lote', type: 'text' },
    { key: 'data', label: 'Data', type: 'date' },
  ];
  const improvementExtraFields = [
    { key: 'fonte_registro', label: 'Origem', type: 'text' },
  ];
  const reposicaoExtraFields = [
    { key: 'descricao_problema', label: 'Descricao do Problema', type: 'textarea' },
    { key: 'modo_falha', label: 'Modo Falha', type: 'text' },
  ];

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showToast(kind, message) {
    if (window.showToast) {
      window.showToast(kind, message);
      return;
    }
    window.alert(message);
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

  function showValidation(message) {
    if (!validationBox || !validationText) return;
    validationText.textContent = String(message || '');
    validationBox.classList.remove('hidden');
  }

  function iconButton({ actionClass, rowId, bqr, title, iconClass }) {
    const attrs = [
      'type="button"',
      'class="btn btn-ghost btn-sm btn-square tooltip tooltip-right ' + actionClass + '"',
      `title="${escapeHtml(title)}"`,
      `aria-label="${escapeHtml(title)}"`,
      `data-tip="${escapeHtml(title)}"`,
    ];
    if (rowId != null) attrs.push(`data-row-id="${escapeHtml(rowId)}"`);
    if (bqr != null) attrs.push(`data-bqr="${escapeHtml(bqr)}"`);
    return `
      <button ${attrs.join(' ')}>
        <i class="${escapeHtml(iconClass || 'bi bi-circle')}" aria-hidden="true"></i>
      </button>
    `;
  }

  function itemRowKey(item) {
    return String(item?._row_key || item?.row_id || '').trim();
  }

  function actionTextButton({ actionClass, rowId, title, label, iconClass, disabled }) {
    const attrs = [
      'type="button"',
      'class="btn btn-primary btn-sm min-h-8 h-8 px-3 gap-1 ' + actionClass + '"',
      `title="${escapeHtml(title)}"`,
      `aria-label="${escapeHtml(title)}"`,
    ];
    if (rowId != null) attrs.push(`data-row-id="${escapeHtml(rowId)}"`);
    if (disabled) attrs.push('disabled');
    return `
      <button ${attrs.join(' ')}>
        ${iconClass ? `<i class="${escapeHtml(iconClass)}"></i>` : ''}
        <span>${escapeHtml(label)}</span>
      </button>
    `;
  }

  function clearValidation() {
    if (!validationBox || !validationText) return;
    validationText.textContent = '';
    validationBox.classList.add('hidden');
  }

  function normalizeText(value) {
    return String(value == null ? '' : value)
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .trim();
  }

  function formatDisplayDate(value) {
    const raw = String(value == null ? '' : value).trim();
    if (!raw) return '';

    const brMatch = raw.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?:\s.*)?$/);
    if (brMatch) {
      const [, day, month, year] = brMatch;
      return `${day.padStart(2, '0')}/${month.padStart(2, '0')}/${year}`;
    }

    const isoMatch = raw.match(/^(\d{4})[/-](\d{2})[/-](\d{2})(?:[T\s].*)?$/);
    if (isoMatch) {
      const [, year, month, day] = isoMatch;
      return `${day}/${month}/${year}`;
    }

    return raw;
  }

  function parseDateValue(value) {
    const raw = String(value == null ? '' : value).trim();
    if (!raw) return null;

    const brMatch = raw.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?:\s.*)?$/);
    if (brMatch) {
      const [, day, month, year] = brMatch;
      const parsed = new Date(Number(year), Number(month) - 1, Number(day));
      return Number.isNaN(parsed.getTime()) ? null : parsed;
    }

    const isoMatch = raw.match(/^(\d{4})[/-](\d{2})[/-](\d{2})(?:[T\s].*)?$/);
    if (isoMatch) {
      const [, year, month, day] = isoMatch;
      const parsed = new Date(Number(year), Number(month) - 1, Number(day));
      return Number.isNaN(parsed.getTime()) ? null : parsed;
    }

    return null;
  }

  function diffDaysFromToday(value) {
    const parsedDate = parseDateValue(value);
    if (!parsedDate) return null;

    const today = new Date();
    const currentDate = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const inputDate = new Date(parsedDate.getFullYear(), parsedDate.getMonth(), parsedDate.getDate());
    return Math.floor((currentDate.getTime() - inputDate.getTime()) / 86400000);
  }

  function getEffectiveMelhoriaStatus(item) {
    const rawStatus = String(item?.status_melhoria == null ? '' : item.status_melhoria).trim();
    if (kind !== 'melhoria') return rawStatus;

    const bqr = String(item?.bqr == null ? '' : item.bqr).trim();
    const dataEmail = String(item?.data_email == null ? '' : item.data_email).trim();
    const respostaEmail = String(item?.resposta_email == null ? '' : item.resposta_email).trim();
    if (!bqr || !dataEmail || respostaEmail) return rawStatus;

    const daysSinceEmail = diffDaysFromToday(dataEmail);
    if (daysSinceEmail == null || daysSinceEmail <= 7) return rawStatus;

    return 'Atrasado';
  }

  function getFieldValue(item, key) {
    if (key === 'status_melhoria') {
      return getEffectiveMelhoriaStatus(item);
    }
    return item && key ? item[key] : '';
  }

  function getFieldDefinition(key) {
    return getFilterableFields().find((field) => field && field.key === key) || null;
  }

  function formatFieldValue(field, value) {
    const raw = String(value == null ? '' : value).trim();
    if (!raw) return '';
    if (field?.type === 'date') {
      return formatDisplayDate(raw);
    }
    return raw;
  }

  function emptyText(value) {
    const raw = String(value == null ? '' : value).trim();
    return raw || '-';
  }

  function detailValueCard(label, value, options = {}) {
    const wideClass = options.wide ? 'md:col-span-2' : '';
    const valueClass = options.multiline ? 'whitespace-pre-wrap break-words leading-6' : 'break-words';
    return `
      <div class="rounded-lg bg-base-200 px-3 py-2 ${wideClass}">
        <div class="text-xs uppercase opacity-60">${escapeHtml(label)}</div>
        <div class="${valueClass}">${escapeHtml(emptyText(value))}</div>
      </div>
    `;
  }

  function setDetailTab(activeTab) {
    if (!detailTabs) return;
    const tab = activeTab || 'dados';
    detailTabs.querySelectorAll('[data-lm-detail-tab]').forEach((button) => {
      button.classList.toggle('tab-active', button.dataset.lmDetailTab === tab);
    });
    if (detailContent) detailContent.classList.toggle('hidden', tab !== 'dados');
    if (detailEvidenceContent) detailEvidenceContent.classList.toggle('hidden', tab !== 'evidencias');
    if (detailResponseContent) detailResponseContent.classList.toggle('hidden', tab !== 'respostas');
  }

  function evidenceIcon(kindValue) {
    const token = String(kindValue || '').toLowerCase();
    if (token === 'image') return 'image';
    if (token === 'video') return 'movie';
    return 'description';
  }

  function renderEvidenceLoading(message) {
    if (!detailEvidenceContent) return;
    detailEvidenceContent.innerHTML = `
      <div class="rounded-2xl border border-dashed border-base-300 bg-base-200/35 p-8 text-center">
        <span class="loading loading-spinner loading-md text-primary"></span>
        <p class="font-semibold mt-3">${escapeHtml(message || 'Carregando evidências...')}</p>
      </div>
    `;
  }

  function renderEvidenceTab(evidence) {
    if (!detailEvidenceContent) return;
    const payload = evidence || {};
    const groups = Array.isArray(payload.groups) ? payload.groups : [];
    const total = Number(payload.total || 0);

    if (!payload.available || total <= 0) {
      detailEvidenceContent.innerHTML = `
        <div class="rounded-2xl border border-dashed border-base-300 bg-base-200/35 p-8 text-center">
          <span class="material-icons text-4xl text-base-content/35">folder_off</span>
          <p class="font-semibold mt-3">${escapeHtml(payload.message || 'Nenhuma evidência encontrada para este BQR.')}</p>
        </div>
      `;
      return;
    }

    const visibleGroups = groups.filter((group) => Array.isArray(group.items) && group.items.length);
    detailEvidenceContent.innerHTML = `
      <div class="mb-4 flex items-center justify-between gap-3 rounded-lg border border-base-300 bg-base-200/35 px-4 py-3">
        <div class="flex items-center gap-3">
          <span class="material-icons text-primary">perm_media</span>
          <div>
            <p class="font-bold">Evidências do ID</p>
            <p class="text-xs text-base-content/55">Imagens, vídeos e arquivos vinculados ao BQR.</p>
          </div>
        </div>
        <span class="badge badge-primary badge-outline">${escapeHtml(total)} item(ns)</span>
      </div>
      <div class="grid gap-4">
        ${visibleGroups.map((group) => {
          const itemsList = Array.isArray(group.items) ? group.items : [];
          return `
            <section class="rounded-lg border border-base-300 bg-base-100 p-4">
              <div class="flex items-center justify-between gap-3">
                <h4 class="font-bold">${escapeHtml(group.label || group.key || 'Evidências')}</h4>
                <span class="badge badge-outline">${escapeHtml(group.count || itemsList.length)} item(ns)</span>
              </div>
              <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                ${itemsList.length ? itemsList.map((file) => {
                  const fileUrl = escapeHtml(file.url || '');
                  const fileName = escapeHtml(file.name || 'Arquivo');
                  const fileMeta = `
                    <div class="flex min-w-0 items-center gap-2 border-t border-base-300 px-3 py-2">
                      <span class="material-icons text-primary text-base">${escapeHtml(evidenceIcon(file.kind))}</span>
                      <span class="min-w-0 flex-1">
                        <span class="block truncate font-semibold" title="${fileName}">${fileName}</span>
                        <span class="block text-xs text-base-content/55">${escapeHtml(file.size || '')}</span>
                      </span>
                      ${file.url ? '<span class="material-icons text-base-content/40 text-base">open_in_new</span>' : ''}
                    </div>`;
                  if (file.url && file.kind === 'image') {
                    return `<a href="${fileUrl}" target="_blank" rel="noopener" class="group overflow-hidden rounded-lg border border-base-300 bg-base-100 transition hover:border-primary hover:shadow-sm">
                      <div class="aspect-video overflow-hidden bg-base-200/55"><img src="${fileUrl}" alt="${fileName}" loading="lazy" class="h-full w-full object-contain transition group-hover:scale-[1.02]"></div>
                      ${fileMeta}
                    </a>`;
                  }
                  if (file.url && file.kind === 'video') {
                    return `<div class="overflow-hidden rounded-lg border border-base-300 bg-base-100">
                      <video controls preload="metadata" class="aspect-video w-full bg-black" src="${fileUrl}"></video>
                      <a href="${fileUrl}" target="_blank" rel="noopener">${fileMeta}</a>
                    </div>`;
                  }
                  if (file.url) {
                    return `<a href="${fileUrl}" target="_blank" rel="noopener" class="overflow-hidden rounded-lg border border-base-300 bg-base-100 transition hover:border-primary hover:shadow-sm">${fileMeta}</a>`;
                  }
                  return `<div class="overflow-hidden rounded-lg border border-base-300 bg-base-100 opacity-70">${fileMeta}</div>`;
                }).join('') : '<p class="text-sm text-base-content/55">Nenhum arquivo nesta categoria.</p>'}
              </div>
            </section>
          `;
        }).join('')}
      </div>
    `;
  }

  function renderDetailData(item) {
    if (!detailContent) return;
    const dataItem = item || {};
    const dadosCards = [
      ['Tipo', dataItem.tipo_id],
      ['Data', dataItem.data],
      ['Colaborador', dataItem.colaborador],
      ['Marca', dataItem.marca],
      ['Modelo', dataItem.modelo],
      ['Part Number', dataItem.part_number],
      ['Part Name', dataItem.part_name],
      ['Qtde', dataItem.qtde],
      ['Lote', dataItem.lote],
      ['Case', dataItem.lote_case],
      ['Origem', dataItem.origem],
      ['Grupo Falha', dataItem.grupo_falha],
      ['Prédio', dataItem.predio],
      ['Modo Falha', dataItem.modo_falha],
      ['Status', dataItem.status_registro],
    ];
    detailContent.innerHTML = [
      ...dadosCards.map(([label, value]) => detailValueCard(label, value)),
      detailValueCard('Descrição do Problema', dataItem.descricao_problema, { wide: true, multiline: true }),
    ].join('');
  }

  function renderResponsesTab(masterItem) {
    if (!detailResponseContent) return;
    const item = masterItem || {};
    detailResponseContent.innerHTML = `
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        ${detailValueCard('Causa Raiz', item.causa_raiz, { wide: true, multiline: true })}
        ${detailValueCard('Ações Contenção', item.acoes_contencao, { wide: true, multiline: true })}
        ${detailValueCard('Ações Definitivas', item.acoes_definitivas, { wide: true, multiline: true })}
        ${detailValueCard('BP', item.breakpoint, { wide: true, multiline: true })}
      </div>
    `;
  }

  function getFilterableFields() {
    const filterable = fields.filter((field) => field && field.key && field.key !== 'row_id');
    const existingKeys = new Set(filterable.map((field) => field.key));
    sharedDisplayFields.forEach((field) => {
      if (!existingKeys.has(field.key)) {
        filterable.push(field);
        existingKeys.add(field.key);
      }
    });
    if (kind === 'melhoria') {
      improvementExtraFields.forEach((field) => {
        if (!existingKeys.has(field.key)) {
          filterable.push(field);
          existingKeys.add(field.key);
        }
      });
    }
    if (kind !== 'reposicao') {
      return filterable;
    }
    reposicaoExtraFields.forEach((field) => {
      if (!existingKeys.has(field.key)) {
        filterable.push(field);
      }
    });
    return filterable;
  }

  function getTableFields() {
    if (configuredTableFields.length) return configuredTableFields;
    const tableFields = [];
    const addedKeys = new Set();
    const pushField = (field) => {
      if (!field || !field.key || field.key === 'row_id' || addedKeys.has(field.key)) return;
      addedKeys.add(field.key);
      tableFields.push(field);
    };

    fields.forEach((field) => {
      pushField(field);
      if (field && field.key === 'part_name') {
        sharedDisplayFields.forEach(pushField);
        if (kind === 'melhoria') improvementExtraFields.forEach(pushField);
      }
      if (kind === 'reposicao' && field && field.key === 'dms') {
        reposicaoExtraFields.forEach(pushField);
      }
    });
    return tableFields;
  }

  function getNacionaisHeaderClass(field) {
    const classesByKey = {
      bqr: 'w-32 min-w-32',
      status_dms: 'w-28 min-w-28 text-center',
      data: 'w-28 min-w-28',
      colaborador: 'w-44 min-w-44',
      versao: 'w-24 min-w-24',
      part_number: 'w-36 min-w-36',
      part_name: 'w-56 min-w-56',
      grupo_falha: 'w-36 min-w-36',
      lote: 'w-32 min-w-32',
      qtde: 'w-20 min-w-20 text-center',
      modo_falha: 'w-40 min-w-40',
      predio: 'w-24 min-w-24',
      descricao: 'w-72 min-w-72',
      diferenca_ok_ng: 'w-44 min-w-44',
      resultado_aba: 'w-36 min-w-36',
      feedback: 'w-64 min-w-64',
    };
    return classesByKey[field?.key] || 'w-40 min-w-40';
  }

  function renderNacionaisCell(field, value, displayValue, currentContent) {
    const text = displayValue || '-';
    let cellClass = 'align-middle px-3 py-3 border-b border-base-200';
    let cellContent = currentContent || text;

    if (field.key === 'bqr') {
      cellClass += ' font-bold text-slate-900';
      cellContent = `<div class="max-w-[7.5rem] whitespace-normal break-words leading-5">${text}</div>`;
    } else if (field.key === 'status_dms') {
      cellClass += ' text-center whitespace-nowrap';
    } else if (field.key === 'data') {
      cellClass += ' whitespace-nowrap text-slate-700';
    } else if (field.key === 'colaborador') {
      cellClass += ' text-slate-700';
      cellContent = `<div class="max-w-[10rem] whitespace-normal break-words leading-5">${text}</div>`;
    } else if (field.key === 'versao') {
      cellClass += ' text-slate-700';
      cellContent = `<div class="max-w-[5.5rem] whitespace-normal break-words leading-5">${text}</div>`;
    } else if (field.key === 'part_number') {
      cellClass += ' font-mono text-xs whitespace-nowrap text-slate-900';
      cellContent = `<span class="rounded bg-base-200 px-2 py-1">${text}</span>`;
    } else if (field.key === 'part_name') {
      cellClass += ' font-semibold text-slate-900';
      cellContent = `<div class="max-w-[13rem] whitespace-normal break-words leading-5">${text}</div>`;
    } else if (field.key === 'qtde') {
      cellClass += ' text-center font-bold tabular-nums';
      cellContent = `<span class="inline-flex min-w-8 justify-center rounded-md bg-base-200 px-2 py-1">${text}</span>`;
    } else if (field.key === 'lote') {
      cellClass += ' font-mono text-xs whitespace-nowrap';
    } else if (['modo_falha', 'predio', 'grupo_falha', 'resultado_aba'].includes(field.key)) {
      cellClass += ' whitespace-nowrap';
    } else if (field.key === 'descricao' || field.type === 'textarea') {
      cellClass += ' text-xs text-slate-700';
      cellContent = `<div class="max-w-[17rem] whitespace-normal break-words leading-5">${text}</div>`;
    }

    return { cellClass, cellContent };
  }

  function updateSearchClearState() {
    if (!searchClear || !searchInput) return;
    const hasValue = Boolean(String(searchInput.value || '').trim());
    searchClear.classList.toggle('hidden', !hasValue);
  }

  function extractYear(value) {
    const match = String(value || '').match(/(?:^|\D)(\d{4})(?:\D|$)/);
    return match ? match[1] : '';
  }

  function populateImprovementFilters() {
    if (!useImprovementFilters) return;
    const previousYear = improvementYearInitialized
      ? String(yearFilter?.value || '')
      : defaultFilterYear;
    const previousStatus = String(statusFilter?.value || '');
    const years = new Set([defaultFilterYear]);
    const statuses = new Set();

    allItems.forEach((item) => {
      const year = extractYear(item.data);
      if (year) years.add(year);
      const status = String(item.status_melhoria || '').trim();
      if (status) statuses.add(status);
    });

    if (yearFilter) {
      const sortedYears = Array.from(years).sort((a, b) => Number(b) - Number(a));
      yearFilter.innerHTML = [
        '<option value="">Todos</option>',
        ...sortedYears.map((year) => `<option value="${escapeHtml(year)}">${escapeHtml(year)}</option>`),
      ].join('');
      yearFilter.value = sortedYears.includes(previousYear) ? previousYear : defaultFilterYear;
    }
    if (statusFilter) {
      const sortedStatuses = Array.from(statuses)
        .sort((a, b) => a.localeCompare(b, 'pt-BR', { sensitivity: 'base' }));
      statusFilter.innerHTML = [
        '<option value="">Todos</option>',
        ...sortedStatuses.map((status) => `<option value="${escapeHtml(status)}">${escapeHtml(status)}</option>`),
      ].join('');
      statusFilter.value = sortedStatuses.includes(previousStatus) ? previousStatus : '';
    }
    improvementYearInitialized = true;
  }

  function isFilterActive() {
    if (useImprovementFilters) {
      return Boolean(String(yearFilter?.value || '').trim() || String(statusFilter?.value || '').trim());
    }
    return Boolean(filterField && filterField.value && filterValue && String(filterValue.value || '').trim() !== '');
  }

  function updateFilterBadge() {
    if (!filterBadge) return;
    filterBadge.classList.toggle('hidden', !isFilterActive());
  }

  function updateResultsCount() {
    if (!resultsCount) return;
    const visible = items.length;
    const total = allItems.length;
    const searching = Boolean(normalizeText(searchInput?.value || ''));
    const filtering = isFilterActive();
    if (searching || filtering) {
      resultsCount.textContent = `Exibindo ${visible} de ${total} registros para ${currentBrand}.`;
      return;
    }
    resultsCount.textContent = `${total} registro(s) carregado(s) para ${currentBrand}.`;
  }

  function renderPagination() {
    if (!pagination) return;
    const totalItems = items.length;
    const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
    currentPage = Math.min(Math.max(1, currentPage), totalPages);
    const firstItem = totalItems ? ((currentPage - 1) * pageSize) + 1 : 0;
    const lastItem = Math.min(currentPage * pageSize, totalItems);

    pagination.classList.toggle('hidden', totalItems === 0);
    pagination.classList.toggle('flex', totalItems > 0);
    if (pageInfo) {
      pageInfo.textContent = `Exibindo ${firstItem}-${lastItem} de ${totalItems}`;
    }
    if (pageCurrent) {
      pageCurrent.textContent = `${currentPage} / ${totalPages}`;
    }
    if (pagePrev) {
      pagePrev.disabled = currentPage <= 1;
    }
    if (pageNext) {
      pageNext.disabled = currentPage >= totalPages;
    }
  }

  function closeFilterPanel() {
    if (!filterPanel) return;
    filterPanel.classList.add('hidden');
  }

  function toggleFilterPanel() {
    if (!filterPanel) return;
    filterPanel.classList.toggle('hidden');
  }

  function populateFilterFieldOptions() {
    if (!filterField) return;
    const previous = filterField.value;
    const options = ['<option value="">Selecione um campo</option>'];
    getFilterableFields().forEach((field) => {
      options.push(`<option value="${escapeHtml(field.key)}">${escapeHtml(field.label || field.key)}</option>`);
    });
    filterField.innerHTML = options.join('');
    if (previous && getFilterableFields().some((field) => field.key === previous)) {
      filterField.value = previous;
    }
  }

  function populateFilterValueOptions() {
    if (!filterValue || !filterField) return;
    const fieldKey = String(filterField.value || '').trim();
    const selectedField = getFieldDefinition(fieldKey);
    const previous = String(filterValue.value || '').trim();
    if (!fieldKey) {
      filterValue.innerHTML = '<option value="">Selecione uma opção</option>';
      filterValue.disabled = true;
      updateFilterBadge();
      return;
    }
    const uniqueValues = Array.from(new Set(
      allItems
        .map((item) => formatFieldValue(selectedField, getFieldValue(item, fieldKey)))
        .filter((value) => value !== '')
    )).sort((a, b) => a.localeCompare(b, 'pt-BR', { sensitivity: 'base' }));
    const options = ['<option value="">Todas as opções</option>'];
    uniqueValues.forEach((value) => {
      options.push(`<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`);
    });
    filterValue.innerHTML = options.join('');
    filterValue.disabled = false;
    if (previous && uniqueValues.includes(previous)) {
      filterValue.value = previous;
    } else {
      filterValue.value = '';
    }
    updateFilterBadge();
  }

  function applyClientFilters() {
    const query = normalizeText(searchInput?.value || '');
    const activeField = String(filterField?.value || '').trim();
    const activeFieldDef = getFieldDefinition(activeField);
    const activeValue = String(filterValue?.value || '').trim();
    const activeYear = useImprovementFilters ? String(yearFilter?.value || '').trim() : '';
    const activeStatus = useImprovementFilters ? normalizeText(statusFilter?.value || '') : '';

    items = allItems.filter((item) => {
      if (activeYear && extractYear(item.data) !== activeYear) {
        return false;
      }
      if (activeStatus && normalizeText(item.status_melhoria || '') !== activeStatus) {
        return false;
      }
      if (activeField && activeValue) {
        const fieldValue = formatFieldValue(activeFieldDef, getFieldValue(item, activeField));
        if (normalizeText(fieldValue) !== normalizeText(activeValue)) {
          return false;
        }
      }

      if (!query) return true;
      return getFilterableFields().some((field) => {
        const value = formatFieldValue(field, getFieldValue(item, field.key));
        return normalizeText(value).includes(query);
      });
    });

    currentPage = 1;
    updateSearchClearState();
    updateFilterBadge();
    updateResultsCount();
    renderTable();
  }

  function renderTabs() {
    if (!tabs) return;
    tabs.innerHTML = '';
    tabs.className = isSqeList ? 'tabs tabs-boxed flex flex-wrap' : 'flex gap-2 mb-6';
    brands.forEach((brand) => {
      const button = document.createElement('button');
      button.type = 'button';
      const isActive = brand === currentBrand;
      if (isSqeList) {
        button.className = `tab h-8 ${isActive ? 'tab-active font-bold' : ''}`;
        button.setAttribute('role', 'tab');
        button.setAttribute('aria-selected', String(isActive));
      } else {
        button.className = isActive
          ? 'px-6 py-2 rounded-lg font-semibold bg-primary text-primary-content shadow-sm transition-all'
          : 'px-6 py-2 rounded-lg font-medium bg-base-200 hover:bg-base-300 transition-all';
      }
      button.textContent = brand;
      button.addEventListener('click', () => {
        currentBrand = brand;
        renderTabs();
        refresh();
      });
      tabs.appendChild(button);
    });
  }

  function sqeStatusClass(value) {
    const status = normalizeText(value);
    if (status.includes('agreed') || status.includes('conclu')) return 'badge-success';
    if (status.includes('reject') || status.includes('atrasado') || status.includes('re-cobrar') || status.includes('re cobrar')) return 'badge-error';
    if (status.includes('return') || status.includes('para enviar')) return 'badge-warning';
    if (status.includes('enviado')) return 'badge-info';
    if (status.includes('validacao')) return 'badge-primary';
    if (status.includes('cancelado') || status.includes('improcedente')) return 'badge-neutral';
    return 'badge-ghost';
  }

  function renderTable() {
    if (!head || !body) return;
    const tableFields = getTableFields();
    
    // Renderizar cabeçalhos com larguras específicas
    const headerClasses = {
      'row_ID': 'w-20',
      'BQR': 'w-28',
      'Marca': 'w-24',
      'Tipo': 'w-24',
      'Part Number': 'w-36',
      'Part Name': 'min-w-48 max-w-72',
      'Grupo de Falha': 'w-44',
      'Lote': 'w-28',
      'Data': 'w-28',
      'Qtde': 'w-20 text-right',
      'Data Email': 'w-28',
      'Status Melhoria': 'w-40',
      'Resposta Email': 'w-28',
      'Causa Raiz': 'min-w-48 max-w-96',
      'Acoes Contencao': 'min-w-48 max-w-96',
      'Acoes Definitivas': 'min-w-48 max-w-96',
      'Observacoes': 'min-w-48 max-w-96',
      'BreakPoint': 'min-w-48 max-w-96',
      'DMS': 'w-24',
      'Descricao do Problema': 'min-w-56 max-w-80',
      'Modo Falha': 'min-w-40 max-w-72',
      'Status DMS': 'w-40',
      'Status': 'w-40',
      'Feedback': 'min-w-48 max-w-96',
    };
    
    const fieldHeaders = tableFields.map((field) => {
      const classes = isNacionaisListagem ? getNacionaisHeaderClass(field) : (headerClasses[field.label] || '');
      return `<th data-field="${escapeHtml(field.key)}" class="${classes}"><span>${escapeHtml(field.label)}</span></th>`;
    }).join('');
    head.innerHTML = `<th class="w-28 font-semibold ${isSqeList ? 'lm-actions-head' : ''}">Ações</th>${fieldHeaders}`;
    if (isNacionaisListagem) {
      head.innerHTML = `<th class="sticky left-0 z-20 w-40 min-w-40 bg-base-200 border-r border-base-300 text-center font-semibold">A&ccedil;&otilde;es</th>${fieldHeaders}`;
    }

    if (!items.length) {
      const hasActiveSearchOrFilter = Boolean(normalizeText(searchInput?.value || '')) || isFilterActive();
      const emptyMessage = hasActiveSearchOrFilter
        ? 'Nenhum registro encontrado com os filtros atuais.'
        : 'Nenhum registro cadastrado para esta marca.';
      body.innerHTML = `
        <tr>
          <td colspan="99" class="text-center py-12">
            <div class="flex flex-col items-center gap-2 text-base-content/55">
              <i class="bi bi-inbox text-4xl" aria-hidden="true"></i>
              <p class="text-sm font-medium">${escapeHtml(emptyMessage)}</p>
            </div>
          </td>
        </tr>
      `;
      renderPagination();
      return;
    }

    const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
    currentPage = Math.min(Math.max(1, currentPage), totalPages);
    const pageStart = (currentPage - 1) * pageSize;
    const pageItems = items.slice(pageStart, pageStart + pageSize);

    body.innerHTML = pageItems.map((item) => {
      const cells = tableFields.map((field) => {
        const rawValue = getFieldValue(item, field.key);
        const value = rawValue == null ? '' : rawValue;
        const formattedValue = formatFieldValue(field, value);
        const displayValue = escapeHtml(formattedValue);
        
        // Aplicar classes específicas por tipo de campo
        let cellClass = `align-top py-2 ${isSqeList ? 'lm-data-cell' : ''}`;
        let cellContent = displayValue;
        
        // Campos numéricos
        if (field.type === 'integer' || field.key === 'qtde') {
          cellClass += ' text-right font-mono';
          if (isSqeList) cellContent = `<span class="lm-qty">${displayValue || '0'}</span>`;
        }
        
        // Campos de texto longo (textarea) - truncar e adicionar tooltip
        if (field.type === 'textarea' || ['part_name', 'causa_raiz', 'acoes_contencao', 'acoes_definitivas', 'observacoes', 'breakpoint', 'feedback', 'descricao_problema'].includes(field.key)) {
          const maxLength = 80;
          const textValue = String(value || '');
          if (isSqeList) {
            cellContent = textValue
              ? `<div class="lm-cell-long" title="${displayValue}">${displayValue}</div>`
              : '<span class="text-base-content/35">-</span>';
          } else if (textValue.length > maxLength) {
            const truncated = textValue.substring(0, maxLength) + '...';
            cellContent = `<div class="max-w-xs" title="${displayValue}">${escapeHtml(truncated)}</div>`;
          } else {
            cellContent = `<div class="max-w-xs break-words">${displayValue}</div>`;
          }
        }

        if (field.key === 'descricao_problema') {
          cellClass += ' text-xs leading-5';
        }

        if (field.key === 'modo_falha') {
          cellClass += ' text-sm';
        }
        
        // Part Number em monospace
        if (field.key === 'part_number') {
          cellClass += ' font-mono text-xs';
          if (isSqeList) {
            cellContent = displayValue
              ? `<span class="lm-part-code">${displayValue}</span>`
              : '<span class="text-base-content/35">-</span>';
          }
        }
        
        // Status com badges
        if (field.key === 'status_melhoria' || field.key === 'status_dms') {
          const statusUpper = String(value).toUpperCase();
          let badgeClass;
          if (isSqeList) {
            badgeClass = `badge badge-sm whitespace-nowrap ${sqeStatusClass(value)}`;
          } else {
            badgeClass = 'badge badge-sm badge-wrap';
            if (statusUpper.includes('ATRASADO') || statusUpper.includes('RE-COBRAR') || statusUpper.includes('RE COBRAR')) {
              badgeClass += ' badge-error';
            } else if (statusUpper.includes('CONCLU') || statusUpper.includes('ENVIADO')) {
              badgeClass += ' badge-success';
            } else if (statusUpper.includes('VALIDAÇÃO') || statusUpper.includes('VALIDACAO')) {
              badgeClass += ' badge-warning';
            } else if (statusUpper.includes('IMPROCEDENTE')) {
              badgeClass += ' badge-neutral';
            } else if (statusUpper.includes('ENVIAR')) {
              badgeClass += ' badge-info';
            } else {
              badgeClass += ' badge-ghost';
            }
          }
          cellClass += ' whitespace-nowrap';
          cellContent = value ? `<span class="${badgeClass}" title="${displayValue}">${displayValue}</span>` : '-';
        }
        
        // Datas formatadas
        if (field.type === 'date' && value) {
          cellClass += ' text-sm';
          cellContent = isSqeList ? `<span class="lm-date">${displayValue}</span>` : displayValue;
        }
        
        // BQR em destaque
        if (field.key === 'bqr') {
          cellClass += ' font-semibold';
          if (isSqeList) {
            cellContent = displayValue
              ? `<span class="lm-bqr-code">${displayValue}</span>`
              : '<span class="text-base-content/35">-</span>';
          }
        }

        if (field.key === 'fonte_registro') {
          const legacy = String(value || '').toLowerCase() === 'legado';
          cellClass += ' whitespace-nowrap';
          cellContent = isSqeList && displayValue
            ? `<span class="badge badge-sm ${legacy ? 'badge-neutral' : 'badge-info'}">${displayValue}</span>`
            : isSqeList
              ? '<span class="text-base-content/35">-</span>'
            : `<span class="badge badge-sm ${legacy ? 'badge-neutral' : 'badge-outline'}">${displayValue}</span>`;
        }

        if (isSqeList && cellContent === displayValue) {
          cellContent = displayValue
            ? `<span class="lm-cell-text" title="${displayValue}">${displayValue}</span>`
            : '<span class="text-base-content/35">-</span>';
        }

        if (isNacionaisListagem) {
          const nacionalCell = renderNacionaisCell(field, value, displayValue, cellContent);
          cellClass = nacionalCell.cellClass;
          cellContent = nacionalCell.cellContent;
        }
        
        return `<td data-field="${escapeHtml(field.key)}" class="${cellClass}">${cellContent}</td>`;
      }).join('');
      
      const actionRowId = itemRowKey(item);
      const itemReadOnly = readOnly || item.is_archived === true;
      const actionButtons = [iconButton({
        actionClass: 'lm-view',
        rowId: actionRowId,
        bqr: item.bqr || '',
        title: 'Visualizar',
        iconClass: 'bi bi-eye'
      })];
      if (!itemReadOnly) {
        actionButtons.push(iconButton({
          actionClass: 'lm-edit',
          rowId: actionRowId,
          title: 'Editar',
          iconClass: 'bi bi-pencil'
        }));
      }
      if (isNacionaisListagem && !itemReadOnly) {
        const alreadySent = normalizeText(item.status_dms) === 'enviado';
        actionButtons.push(actionTextButton({
          actionClass: 'lm-send',
          rowId: item.row_id,
          title: alreadySent ? 'BQR ja enviado' : 'Marcar BQR como Enviado',
          label: alreadySent ? 'Enviado' : 'Enviar',
          iconClass: alreadySent ? 'bi bi-check2-circle' : 'bi bi-send',
          disabled: alreadySent,
        }));
      }
      return `
        <tr class="lm-data-row hover:bg-base-200/50 transition-colors">
          <td class="${isNacionaisListagem ? 'sticky left-0 z-[1] w-40 min-w-40 bg-base-100 border-r border-base-300 px-3 py-3 align-middle' : `whitespace-nowrap py-2 ${isSqeList ? 'lm-actions-cell' : ''}`}">
            <div class="${isSqeList ? 'lm-row-actions' : `flex items-center ${isNacionaisListagem ? 'justify-center' : 'justify-start'} gap-1`}">
              ${actionButtons.join('')}
            </div>
          </td>
          ${cells}
        </tr>
      `;
    }).join('');
    renderPagination();
  }

  function buildFieldControl(field, value, isEditing) {
    const wrapper = document.createElement('div');
    wrapper.className = field.type === 'textarea' ? 'form-control md:col-span-2' : 'form-control';

    const label = document.createElement('label');
    label.className = 'label py-0 pb-1';
    const labelText = document.createElement('span');
    labelText.className = 'label-text text-xs font-semibold';
    labelText.textContent = field.label;
    label.appendChild(labelText);
    wrapper.appendChild(label);

    let control;
    if (field.type === 'textarea') {
      control = document.createElement('textarea');
      control.rows = 4;
      control.className = 'textarea textarea-bordered w-full';
    } else if (field.type === 'select') {
      control = document.createElement('select');
      control.className = 'select select-bordered w-full';
      const options = Array.isArray(field.options) ? field.options : [];
      const placeholder = document.createElement('option');
      placeholder.value = '';
      placeholder.textContent = 'Selecione uma opcao';
      control.appendChild(placeholder);
      options.forEach((optionValue) => {
        const option = document.createElement('option');
        option.value = optionValue;
        option.textContent = optionValue;
        control.appendChild(option);
      });
    } else {
      control = document.createElement('input');
      control.type = field.type === 'date' ? 'date' : field.type === 'integer' ? 'number' : 'text';
      control.className = 'input input-bordered w-full';
    }

    control.id = `lm-field-${field.key}`;
    label.htmlFor = control.id;
    control.value = value == null ? '' : value;
    const editableExisting = field.edit_existing === true;
    const shouldLock = Boolean(field.readonly) || (isEditing && !editableExisting) || (!isAdmin && !isEditing);
    if ('readOnly' in control) control.readOnly = shouldLock;
    if ('disabled' in control) control.disabled = shouldLock;
    if (field.key === 'marca') control.value = currentBrand;
    wrapper.appendChild(control);
    return wrapper;
  }

  async function refreshReposicaoDynamicPreview() {
    if (kind !== 'reposicao') return;
    const dmsInput = document.getElementById('lm-field-dms');
    const statusInput = document.getElementById('lm-field-status_dms');
    const feedbackInput = document.getElementById('lm-field-feedback');
    if (!dmsInput || !statusInput || !feedbackInput) return;

    const currentToken = ++dmsPreviewToken;
    const dmsValue = String(dmsInput.value || '').trim();
    if (!dmsPreviewUrl) {
      statusInput.value = dmsValue ? 'ENVIADO' : 'PARA ENVIAR';
      feedbackInput.value = '';
      return;
    }

    try {
      const url = new URL(dmsPreviewUrl, window.location.origin);
      url.searchParams.set('dms', dmsValue);
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await response.json().catch(() => ({ ok: false }));
      if (currentToken !== dmsPreviewToken) return;
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      statusInput.value = String(data.status_dms || '');
      feedbackInput.value = String(data.feedback || '');
    } catch (error) {
      statusInput.value = dmsValue ? 'ENVIADO' : 'PARA ENVIAR';
      feedbackInput.value = '';
    }
  }

  function openModal(item) {
    if (readOnly) return;
    editingItem = item || null;
    clearValidation();
    if (modalTitle) modalTitle.textContent = item ? 'Editar Registro' : 'Novo Registro';
    if (modalSubtitle) {
      modalSubtitle.textContent = item && item.bqr ? `BQR: ${item.bqr}` : `Marca ativa: ${currentBrand}`;
    }
    if (formGrid) {
      formGrid.innerHTML = '';
      let fieldsToRender = item
        ? fields.filter((field) => field.edit_existing === true)
        : fields;
      if (item && kind === 'reposicao') {
        const dynamicFields = ['status_dms', 'feedback'];
        fieldsToRender = fields.filter((field) => field.edit_existing === true || dynamicFields.includes(field.key));
      }
      fieldsToRender.forEach((field) => {
        const value = item ? item[field.key] : (field.key === 'marca' ? currentBrand : '');
        formGrid.appendChild(buildFieldControl(field, value, Boolean(item)));
      });
    }
    if (item && kind === 'reposicao') {
      const dmsInput = document.getElementById('lm-field-dms');
      if (dmsInput) {
        dmsInput.addEventListener('input', () => {
          refreshReposicaoDynamicPreview();
        });
      }
      refreshReposicaoDynamicPreview();
    }
    if (modal && modal.showModal) modal.showModal();
  }

  function readFormPayload() {
    const payload = { marca: currentBrand };
    if (editingItem && editingItem.row_id != null) {
      payload.row_id = editingItem.row_id;
    }
    fields.forEach((field) => {
      const input = document.getElementById(`lm-field-${field.key}`);
      if (!input) return;
      payload[field.key] = input.value;
    });
    return payload;
  }

  async function refresh() {
    if (!dataUrl) return;
    const url = new URL(dataUrl, window.location.origin);
    url.searchParams.set('marca', currentBrand);
    
    // Mostrar loading
    const loadingEl = document.getElementById('lm-loading');
    const refreshOriginal = btnRefresh?.innerHTML || '';
    if (loadingEl) loadingEl.classList.remove('hidden');
    if (btnRefresh) {
      btnRefresh.disabled = true;
      btnRefresh.innerHTML = '<span class="loading loading-spinner loading-xs"></span> Atualizando';
    }
    if (body) body.innerHTML = '';
    
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      allItems = Array.isArray(data.items) ? data.items : [];
      if (useImprovementFilters) {
        populateImprovementFilters();
      } else {
        populateFilterFieldOptions();
        populateFilterValueOptions();
      }
      applyClientFilters();
    } catch (error) {
      allItems = [];
      items = [];
      updateResultsCount();
      body.innerHTML = `
        <tr>
          <td colspan="99" class="text-center py-12">
            <div class="flex flex-col items-center gap-2 text-error">
              <i class="bi bi-exclamation-triangle text-4xl" aria-hidden="true"></i>
              <p class="font-semibold">${escapeHtml(error.message || 'Erro ao carregar dados.')}</p>
              <button class="btn btn-sm btn-outline mt-2" onclick="location.reload()">Tentar novamente</button>
            </div>
          </td>
        </tr>
      `;
    } finally {
      if (loadingEl) loadingEl.classList.add('hidden');
      if (btnRefresh) {
        btnRefresh.disabled = false;
        btnRefresh.innerHTML = refreshOriginal;
      }
    }
  }

  async function saveCurrent() {
    if (readOnly || !saveUrl) return;
    clearValidation();
    const payload = readFormPayload();
    if (kind === 'reposicao' && editingItem) {
      payload.status_dms = document.getElementById('lm-field-status_dms')?.value || '';
      payload.feedback = document.getElementById('lm-field-feedback')?.value || '';
    }
    const hasMeaningfulField = fields.some((field) => {
      if (field.key === 'row_id' || field.key === 'marca') return false;
      return String(payload[field.key] || '').trim() !== '';
    });
    if (!hasMeaningfulField) {
      showValidation('Preencha ao menos um campo antes de salvar.');
      return;
    }
    const saveOriginal = btnSave?.innerHTML || '';
    if (btnSave) {
      btnSave.disabled = true;
      btnSave.innerHTML = '<span class="loading loading-spinner loading-sm"></span> Salvando';
    }
    try {
      const response = await fetch(saveUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload),
        credentials: 'same-origin',
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      showToast('success', 'Registro salvo com sucesso.');
      if (modal && modal.close) modal.close();
      refresh();
    } catch (error) {
      showValidation(error.message || 'Erro ao salvar registro.');
    } finally {
      if (btnSave) {
        btnSave.disabled = false;
        btnSave.innerHTML = saveOriginal;
      }
    }
  }

  async function sendNacionalRow(rowId, button) {
    if (!isNacionaisListagem || !saveUrl || !rowId) return;
    const item = items.find((entry) => itemRowKey(entry) === String(rowId || '').trim());
    if (!item) {
      showToast('error', 'Registro nao encontrado na listagem atual.');
      return;
    }
    if (normalizeText(item.status_dms) === 'enviado') {
      showToast('success', 'Este BQR ja esta marcado como Enviado.');
      return;
    }

    const originalHtml = button ? button.innerHTML : '';
    if (button) {
      button.disabled = true;
      button.innerHTML = '<span class="loading loading-spinner loading-xs"></span><span>Enviando</span>';
    }

    try {
      const response = await fetch(saveUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          row_id: item.row_id,
          status_dms: 'Enviado',
          feedback: item.feedback || '',
        }),
        credentials: 'same-origin',
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      showToast('success', 'BQR marcado como Enviado.');
      refresh();
    } catch (error) {
      if (button) {
        button.disabled = false;
        button.innerHTML = originalHtml;
      }
      showToast('error', error.message || 'Erro ao marcar BQR como Enviado.');
    }
  }

  async function viewBqr(bqr, rowId) {
    if (!detailUrl || !bqr) return;
    const requestedBqr = String(bqr || '').trim();
    const masterItem = items.find((entry) => itemRowKey(entry) === String(rowId || '').trim()) || {};
    currentDetailBqr = requestedBqr;
    currentDetailEvidenceLoaded = false;
    currentDetailEvidenceLoading = false;

    if (detailTitle) detailTitle.textContent = masterItem.bqr || requestedBqr || 'Detalhes do BQR';
    if (detailSubtitle) detailSubtitle.textContent = 'Carregando dados do BQR...';
    if (detailTabs) {
      detailTabs.classList.toggle('hidden', !['melhoria', 'reposicao'].includes(kind));
    }
    renderDetailData(masterItem);
    renderResponsesTab(masterItem);
    renderEvidenceLoading('As evidências serão carregadas ao abrir esta aba.');
    setDetailTab('dados');
    if (detailModal && detailModal.showModal) detailModal.showModal();

    try {
      const url = new URL(detailUrl, window.location.origin);
      url.searchParams.set('bqr', bqr);
      url.searchParams.set('include_evidence', '0');
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${response.status}`);
      if (currentDetailBqr !== requestedBqr) return;
      const item = data.item || {};
      if (detailTitle) detailTitle.textContent = item.bqr || 'Detalhes do BQR';
      if (detailSubtitle) detailSubtitle.textContent = item.fonte_banco ? `Origem: ${item.fonte_banco}` : '';
      renderDetailData(item);
      renderResponsesTab(data.master_item && Object.keys(data.master_item).length ? data.master_item : masterItem);
    } catch (error) {
      if (detailSubtitle) detailSubtitle.textContent = 'Dados complementares indisponíveis no momento.';
      showToast('error', error.message || 'Erro ao consultar BQR.');
    }
  }

  async function loadDetailEvidence() {
    if (!detailUrl || !currentDetailBqr || currentDetailEvidenceLoaded || currentDetailEvidenceLoading) return;
    const requestedBqr = currentDetailBqr;
    currentDetailEvidenceLoading = true;
    renderEvidenceLoading('Carregando evidências...');
    try {
      const url = new URL(detailUrl, window.location.origin);
      url.searchParams.set('bqr', requestedBqr);
      url.searchParams.set('include_evidence', '1');
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${response.status}`);
      if (currentDetailBqr !== requestedBqr) return;
      renderEvidenceTab(data.evidence || {});
      currentDetailEvidenceLoaded = true;
    } catch (error) {
      if (currentDetailBqr === requestedBqr) {
        renderEvidenceTab({
          available: false,
          total: 0,
          message: error.message || 'Não foi possível carregar as evidências agora.',
          groups: [],
        });
      }
    } finally {
      if (currentDetailBqr === requestedBqr) currentDetailEvidenceLoading = false;
    }
  }

  async function exportCurrentBrand() {
    if (!exportUrl) return;
    const url = new URL(exportUrl, window.location.origin);
    url.searchParams.set('marca', currentBrand);
    window.location.href = url.toString();
  }

  function buildBiUrl() {
    if (!biUrl) return '';
    const url = new URL(biUrl, window.location.origin);
    if (currentBrand) url.searchParams.set('marca', currentBrand);
    if (readOnly) url.searchParams.set('arquivo', '1');
    if (biToken) url.searchParams.set('token', biToken);
    return url.toString();
  }

  async function copyCurrentBiLink() {
    const url = buildBiUrl();
    if (!url) {
      showToast('error', 'Link do BI indisponível para esta lista.');
      return;
    }
    try {
      await copyText(url);
      showToast('success', `Link do BI copiado para ${currentBrand}.`);
    } catch (_error) {
      showToast('error', 'Não foi possível copiar o link do BI.');
    }
  }

  async function importCurrentBrand(file) {
    if (!isAdmin || !importUrl || !file) return;
    const formData = new FormData();
    formData.append('marca', currentBrand);
    formData.append('file', file);
    const importOriginal = btnImport?.innerHTML || '';
    if (btnImport) {
      btnImport.disabled = true;
      btnImport.innerHTML = '<span class="loading loading-spinner loading-xs"></span> Importando';
    }
    try {
      const response = await fetch(importUrl, {
        method: 'POST',
        body: formData,
        credentials: 'same-origin',
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${response.status}`);
      showToast('success', `Importacao concluida. Inseridos: ${data.inserted || 0}. Atualizados: ${data.updated || 0}.`);
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao importar arquivo.');
    } finally {
      if (btnImport) {
        btnImport.disabled = false;
        btnImport.innerHTML = importOriginal;
      }
    }
  }

  async function deleteRow(rowId) {
    if (!window.confirm('Deseja excluir este registro?')) return;
    try {
      const response = await fetch(deleteUrlTemplate.replace('__ROW_ID__', String(rowId)), {
        method: 'POST',
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      showToast('success', 'Registro excluido com sucesso.');
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao excluir registro.');
    }
  }

  if (btnRefresh) btnRefresh.addEventListener('click', refresh);
  if (btnExport) btnExport.addEventListener('click', exportCurrentBrand);
  if (btnCopyBi) btnCopyBi.addEventListener('click', copyCurrentBiLink);
  if (btnImport) btnImport.addEventListener('click', () => importFile && importFile.click());
  if (btnSave && !readOnly && saveUrl) btnSave.addEventListener('click', saveCurrent);
  if (importFile) {
    importFile.addEventListener('change', () => {
      const file = importFile.files && importFile.files[0] ? importFile.files[0] : null;
      if (!file) return;
      importCurrentBrand(file).finally(() => { importFile.value = ''; });
    });
  }

  if (body) {
    body.addEventListener('click', (event) => {
      const viewButton = event.target.closest('.lm-view');
      if (viewButton) {
        viewBqr(String(viewButton.dataset.bqr || ''), String(viewButton.dataset.rowId || ''));
        return;
      }
      const editButton = event.target.closest('.lm-edit');
      if (editButton) {
        const rowId = String(editButton.dataset.rowId || '').trim();
        const item = items.find((entry) => itemRowKey(entry) === rowId);
        openModal(item || null);
        return;
      }
      const sendButton = event.target.closest('.lm-send');
      if (sendButton) {
        sendNacionalRow(String(sendButton.dataset.rowId || '').trim(), sendButton);
        return;
      }
      const deleteButton = event.target.closest('.lm-delete');
      if (deleteButton) {
        deleteRow(Number(deleteButton.dataset.rowId || 0));
      }
    });
  }

  if (searchInput) {
    searchInput.addEventListener('input', () => {
      window.clearTimeout(searchDebounceTimer);
      searchDebounceTimer = window.setTimeout(applyClientFilters, 180);
    });
  }

  if (searchClear) {
    searchClear.addEventListener('click', () => {
      if (!searchInput) return;
      window.clearTimeout(searchDebounceTimer);
      searchInput.value = '';
      applyClientFilters();
      searchInput.focus();
    });
  }

  if (filterToggle) {
    filterToggle.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopPropagation();
      toggleFilterPanel();
    });
  }

  if (filterPanel) {
    filterPanel.addEventListener('click', (event) => {
      event.stopPropagation();
    });
  }

  if (filterField) {
    filterField.addEventListener('change', () => {
      populateFilterValueOptions();
      applyClientFilters();
    });
  }

  if (filterValue) {
    filterValue.addEventListener('change', () => {
      applyClientFilters();
    });
  }

  yearFilter?.addEventListener('change', applyClientFilters);
  statusFilter?.addEventListener('change', applyClientFilters);

  pageSizeSelect?.addEventListener('change', () => {
    const selectedSize = Number(pageSizeSelect.value || 50);
    pageSize = [25, 50, 100].includes(selectedSize) ? selectedSize : 50;
    currentPage = 1;
    renderTable();
  });

  pagePrev?.addEventListener('click', () => {
    if (currentPage <= 1) return;
    currentPage -= 1;
    renderTable();
  });

  pageNext?.addEventListener('click', () => {
    const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
    if (currentPage >= totalPages) return;
    currentPage += 1;
    renderTable();
  });

  if (filterClear) {
    filterClear.addEventListener('click', () => {
      if (filterField) filterField.value = '';
      if (filterValue) {
        filterValue.value = '';
        filterValue.innerHTML = '<option value="">Selecione uma opção</option>';
        filterValue.disabled = true;
      }
      applyClientFilters();
    });
  }

  if (filterClose) {
    filterClose.addEventListener('click', () => {
      closeFilterPanel();
    });
  }

  if (detailTabs) {
    detailTabs.addEventListener('click', (event) => {
      const tabButton = event.target.closest('[data-lm-detail-tab]');
      if (!tabButton) return;
      const targetTab = tabButton.dataset.lmDetailTab || 'dados';
      setDetailTab(targetTab);
      if (targetTab === 'evidencias') {
        loadDetailEvidence();
      }
    });
  }

  document.addEventListener('click', (event) => {
    if (!filterPanel || filterPanel.classList.contains('hidden')) return;
    const target = event.target;
    if (filterPanel.contains(target) || filterToggle?.contains(target)) return;
    closeFilterPanel();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    closeFilterPanel();
  });

  renderTabs();
  if (!useImprovementFilters) {
    populateFilterFieldOptions();
    populateFilterValueOptions();
  }
  updateSearchClearState();
  updateFilterBadge();
  updateResultsCount();
  refresh();
});
