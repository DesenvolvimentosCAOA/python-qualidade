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
  const stateKey = root.dataset.stateKey || '';
  const chipsEl = document.getElementById('lm-active-chips');
  const legendEl = document.getElementById('lm-status-legend');
  const NO_DATE_VALUE = '__sem_data__';
  const STATUS_TONES = ['success', 'error', 'warning', 'info', 'primary', 'neutral'];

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
  // SQE: filtros combináveis, ordenação e visão lembrada (URL + navegador).
  let activeFilters = [];
  let sortState = { key: '', dir: '' };
  let pendingPage = 0;
  let initialYear = null;
  let initialStatus = null;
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

  async function confirmAction(message) {
    if (typeof window.confirmDialog === 'function') return window.confirmDialog(message);
    return window.confirm(message);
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
    if (isSqeList) {
      renderEvidenceTabSqe(evidence);
      return;
    }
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

  // ---------- Cards do detalhe do BQR (SQE) ----------
  const detailSummary = (() => {
    if (!isSqeList || !detailModal) return null;
    detailModal.querySelector('.modal-box')?.classList.add('lm-sqe-detail');
    const holder = document.createElement('div');
    holder.id = 'lm-detail-summary';
    holder.className = 'lm-detail-summary';
    detailTabs?.parentNode?.insertBefore(holder, detailTabs);
    return holder;
  })();

  function hasValue(value) {
    return String(value == null ? '' : value).trim() !== '';
  }

  function copyButton(value, label) {
    if (!hasValue(value)) return '';
    return `<button type="button" class="lm-copy" data-copy="${escapeHtml(value)}" title="Copiar ${escapeHtml(label)}" aria-label="Copiar ${escapeHtml(label)}"><i class="bi bi-copy" aria-hidden="true"></i></button>`;
  }

  function detailField(label, value, icon, options = {}) {
    const filled = hasValue(value);
    const display = options.date ? formatDisplayDate(value) : String(value == null ? '' : value).trim();
    return `
      <div class="lm-dl-item${options.wide ? ' is-wide' : ''}">
        <dt><i class="bi ${escapeHtml(icon)}" aria-hidden="true"></i>${escapeHtml(label)}</dt>
        <dd class="${filled ? '' : 'is-empty'}${options.multiline ? ' is-multiline' : ''}${options.mono ? ' is-mono' : ''}">${filled ? escapeHtml(display) : 'Não informado'}${filled && options.copy ? copyButton(display, label) : ''}</dd>
      </div>`;
  }

  function detailSection(title, icon, content, extraClass = '') {
    return `
      <section class="lm-detail-card ${extraClass}">
        <header><i class="bi ${escapeHtml(icon)}" aria-hidden="true"></i><h4>${escapeHtml(title)}</h4></header>
        <dl class="lm-dl">${content}</dl>
      </section>`;
  }

  function renderDetailSummarySqe(detailItem, masterItem) {
    if (!detailSummary) return;
    const summary = summaryMarkup(detailItem, masterItem);
    detailSummary.className = summary.className;
    detailSummary.innerHTML = summary.html;
  }

  function summaryMarkup(detailItem, masterItem) {
    const master = masterItem || {};
    const detail = detailItem || {};
    const bqr = master.bqr || detail.bqr || '';
    const status = String(getFieldValue(master, statusFieldKey()) || '').trim();
    const tone = status ? rowStatusTone(master) : '';
    const pick = (key) => (hasValue(master[key]) ? master[key] : detail[key]);
    const facts = [
      ['Part Number', pick('part_number'), true],
      ['Part Name', pick('part_name')],
      ['Qtde', pick('qtde')],
      ['Data', formatDisplayDate(pick('data'))],
    ];
    if (kind === 'reposicao') {
      facts.push(['DMS', master.dms, true]);
    } else {
      facts.push(['Data e-mail', formatDisplayDate(master.data_email)]);
      facts.push(['Resposta e-mail', formatDisplayDate(master.resposta_email)]);
      const days = hasValue(master.data_email) && !hasValue(master.resposta_email) ? diffDaysFromToday(master.data_email) : null;
      if (days != null && days >= 0) facts.push(['Sem resposta há', `${days} dia${days === 1 ? '' : 's'}`]);
    }
    const className = `lm-detail-summary${tone ? ` lm-tone-${tone}` : ''}`;
    const html = `
      <div class="lm-detail-summary-head">
        ${status ? `<span class="badge badge-sm ${sqeStatusClass(status)}">${escapeHtml(status)}</span>` : '<span class="badge badge-sm badge-ghost">Sem status</span>'}
        ${master.is_archived ? '<span class="badge badge-sm badge-outline">Legado</span>' : ''}
        ${bqr ? `<button type="button" class="btn btn-ghost btn-xs gap-1 ml-auto" data-copy="${escapeHtml(bqr)}"><i class="bi bi-copy" aria-hidden="true"></i>Copiar BQR</button>` : ''}
      </div>
      <dl class="lm-detail-facts">
        ${facts.map(([label, value, copy]) => `
          <div><dt>${escapeHtml(label)}</dt><dd class="${hasValue(value) ? '' : 'is-empty'}">${hasValue(value) ? escapeHtml(value) : '—'}${copy ? copyButton(value, label) : ''}</dd></div>`).join('')}
      </dl>
      ${kind === 'reposicao' && hasValue(master.feedback) ? `<p class="lm-detail-feedback"><i class="bi bi-chat-square-quote" aria-hidden="true"></i>${escapeHtml(master.feedback)}</p>` : ''}`;
    return { className, html };
  }

  function renderDetailDataSqe(item) {
    const data = item || {};
    detailContent.innerHTML = `
      <div class="lm-detail-grid">
        ${detailSection('Registro', 'bi-journal-text', [
          detailField('Tipo', data.tipo_id, 'bi-tag'),
          detailField('Data', data.data, 'bi-calendar3', { date: true }),
          detailField('Status do registro', data.status_registro, 'bi-flag'),
          detailField('Colaborador', data.colaborador, 'bi-person'),
          detailField('Origem', data.origem, 'bi-geo-alt'),
          detailField('Prédio', data.predio, 'bi-building'),
        ].join(''))}
        ${detailSection('Veículo e peça', 'bi-car-front', [
          detailField('Marca', data.marca, 'bi-badge-tm'),
          detailField('Modelo', data.modelo, 'bi-car-front-fill'),
          detailField('Part Number', data.part_number, 'bi-upc', { mono: true, copy: true }),
          detailField('Part Name', data.part_name, 'bi-gear'),
          detailField('Qtde', data.qtde, 'bi-123'),
        ].join(''))}
        ${detailSection('Rastreabilidade', 'bi-box-seam', [
          detailField('Lote', data.lote, 'bi-boxes', { mono: true }),
          detailField('Case', data.lote_case, 'bi-archive', { mono: true }),
        ].join(''))}
        ${detailSection('Falha', 'bi-exclamation-triangle', [
          detailField('Grupo de falha', data.grupo_falha, 'bi-diagram-2'),
          detailField('Modo de falha', data.modo_falha, 'bi-lightning'),
          detailField('Descrição do problema', data.descricao_problema, 'bi-card-text', { wide: true, multiline: true }),
        ].join(''), 'is-wide')}
      </div>`;
  }

  function renderResponsesTabSqe(masterItem) {
    const item = masterItem || {};
    const answers = [
      ['Causa raiz', item.causa_raiz, 'bi-search'],
      ['Ações de contenção', item.acoes_contencao, 'bi-shield-exclamation'],
      ['Ações definitivas', item.acoes_definitivas, 'bi-check2-circle'],
      ['BreakPoint', item.breakpoint, 'bi-signpost-split'],
      ['Observações', item.observacoes, 'bi-chat-left-dots'],
    ];
    const filled = answers.filter(([, value]) => hasValue(value)).length;
    detailResponseContent.innerHTML = `
      <div class="lm-response-progress">
        <span>${filled} de ${answers.length} respostas preenchidas</span>
        <progress class="progress progress-primary" value="${filled}" max="${answers.length}" aria-label="Respostas preenchidas"></progress>
      </div>
      <div class="lm-detail-grid">
        ${answers.map(([label, value, icon]) => `
          <section class="lm-detail-card is-wide${hasValue(value) ? '' : ' is-pending'}">
            <header><i class="bi ${icon}" aria-hidden="true"></i><h4>${escapeHtml(label)}</h4>${hasValue(value) ? '' : '<span class="badge badge-ghost badge-sm">Pendente</span>'}</header>
            <p class="lm-response-text${hasValue(value) ? '' : ' is-empty'}">${hasValue(value) ? escapeHtml(value) : 'Ainda não respondido pelo fornecedor.'}</p>
          </section>`).join('')}
      </div>`;
  }

  function evidenceBootstrapIcon(kindValue) {
    const token = String(kindValue || '').toLowerCase();
    if (token === 'image') return 'bi-image';
    if (token === 'video') return 'bi-film';
    return 'bi-file-earmark-text';
  }

  function renderEvidenceTabSqe(evidence) {
    const payload = evidence || {};
    const groups = (Array.isArray(payload.groups) ? payload.groups : []).filter((group) => Array.isArray(group.items) && group.items.length);
    const total = Number(payload.total || 0);
    if (!payload.available || total <= 0 || !groups.length) {
      detailEvidenceContent.innerHTML = `
        <div class="lm-evidence-empty">
          <i class="bi bi-folder-x" aria-hidden="true"></i>
          <p>${escapeHtml(payload.message || 'Nenhuma evidência encontrada para este BQR.')}</p>
        </div>`;
      return;
    }
    const fileCard = (file) => {
      const name = escapeHtml(file.name || 'Arquivo');
      const url = escapeHtml(file.url || '');
      const meta = `
        <span class="lm-evidence-meta">
          <i class="bi ${evidenceBootstrapIcon(file.kind)}" aria-hidden="true"></i>
          <span><strong title="${name}">${name}</strong><small>${escapeHtml(file.size || '')}</small></span>
          ${file.url ? '<i class="bi bi-box-arrow-up-right" aria-hidden="true"></i>' : ''}
        </span>`;
      if (file.url && file.kind === 'image') {
        return `<a class="lm-evidence-card" href="${url}" target="_blank" rel="noopener">
          <span class="lm-evidence-thumb"><img src="${url}" alt="${name}" loading="lazy" decoding="async" onerror="this.parentElement.classList.add('is-broken'); this.remove();"><i class="bi bi-image" aria-hidden="true"></i></span>${meta}</a>`;
      }
      if (file.url && file.kind === 'video') {
        return `<div class="lm-evidence-card"><video class="lm-evidence-thumb" controls preload="none" src="${url}"></video><a href="${url}" target="_blank" rel="noopener">${meta}</a></div>`;
      }
      return file.url
        ? `<a class="lm-evidence-card is-file" href="${url}" target="_blank" rel="noopener">${meta}</a>`
        : `<div class="lm-evidence-card is-file is-unavailable">${meta}</div>`;
    };
    detailEvidenceContent.innerHTML = `
      <div class="lm-evidence-head"><i class="bi bi-images" aria-hidden="true"></i><span>${escapeHtml(total)} ${total === 1 ? 'arquivo' : 'arquivos'} vinculados ao BQR</span></div>
      ${groups.map((group) => `
        <section class="lm-evidence-group">
          <header><h4>${escapeHtml(group.label || group.key || 'Evidências')}</h4><span class="badge badge-ghost badge-sm">${escapeHtml(group.count || group.items.length)}</span></header>
          <div class="lm-evidence-grid">${group.items.map(fileCard).join('')}</div>
        </section>`).join('')}`;
  }

  function renderDetailData(item) {
    if (!detailContent) return;
    if (isSqeList) {
      renderDetailDataSqe(item);
      return;
    }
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
    if (isSqeList) {
      renderResponsesTabSqe(masterItem);
      return;
    }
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
      : (initialYear !== null ? initialYear : defaultFilterYear);
    const previousStatus = improvementYearInitialized
      ? String(statusFilter?.value || '')
      : String(initialStatus || statusFilter?.value || '');
    const years = new Set([defaultFilterYear]);
    const statuses = new Set();
    let withoutDate = 0;

    allItems.forEach((item) => {
      const year = extractYear(item.data);
      if (year) years.add(year);
      else withoutDate += 1;
      // Mesmo valor exibido na tabela (inclui o status calculado "Atrasado").
      const status = String(getFieldValue(item, 'status_melhoria') || '').trim();
      if (status) statuses.add(status);
    });

    if (yearFilter) {
      const sortedYears = Array.from(years).sort((a, b) => Number(b) - Number(a));
      yearFilter.innerHTML = [
        '<option value="">Todos os anos</option>',
        ...sortedYears.map((year) => `<option value="${escapeHtml(year)}">${escapeHtml(year)}</option>`),
        `<option value="${NO_DATE_VALUE}">Sem data (${withoutDate})</option>`,
      ].join('');
      const validYears = ['', NO_DATE_VALUE, ...sortedYears];
      yearFilter.value = validYears.includes(previousYear) ? previousYear : defaultFilterYear;
    }
    if (statusFilter) {
      const sortedStatuses = Array.from(statuses)
        .sort((a, b) => a.localeCompare(b, 'pt-BR', { sensitivity: 'base' }));
      statusFilter.innerHTML = [
        '<option value="">Todos os status</option>',
        ...sortedStatuses.map((status) => `<option value="${escapeHtml(status)}">${escapeHtml(status)}</option>`),
      ].join('');
      statusFilter.value = sortedStatuses.includes(previousStatus) ? previousStatus : '';
    }
    improvementYearInitialized = true;
  }

  function isFilterActive() {
    if (isSqeList && activeFilters.length) return true;
    if (useImprovementFilters) {
      return Boolean(String(yearFilter?.value || '').trim() || String(statusFilter?.value || '').trim());
    }
    return Boolean(filterField && filterField.value && filterValue && String(filterValue.value || '').trim() !== '');
  }

  function updateFilterBadge() {
    if (!filterBadge) return;
    if (isSqeList) {
      filterBadge.textContent = String(activeFilters.length);
      filterBadge.classList.toggle('hidden', activeFilters.length === 0);
      return;
    }
    filterBadge.classList.toggle('hidden', !isFilterActive());
  }

  function updateResultsCount() {
    if (!resultsCount) return;
    const visible = items.length;
    const total = allItems.length;
    if (isSqeList) {
      const searchingOrFiltering = Boolean(normalizeText(searchInput?.value || '')) || isFilterActive();
      let text = searchingOrFiltering
        ? `${visible} de ${total} registros · ${currentBrand}`
        : `${total} registros · ${currentBrand}`;
      const selectedYear = useImprovementFilters ? String(yearFilter?.value || '') : '';
      if (selectedYear && selectedYear !== NO_DATE_VALUE) {
        const withoutDate = allItems.filter((item) => !extractYear(item.data)).length;
        if (withoutDate) text += ` · ${withoutDate} sem data fora do filtro de ano`;
      }
      resultsCount.textContent = text;
      return;
    }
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

  function applyClientFilters(options = {}) {
    const query = normalizeText(searchInput?.value || '');
    const activeField = String(filterField?.value || '').trim();
    const activeFieldDef = getFieldDefinition(activeField);
    const activeValue = String(filterValue?.value || '').trim();
    const activeYear = useImprovementFilters ? String(yearFilter?.value || '').trim() : '';
    const activeStatus = useImprovementFilters ? normalizeText(statusFilter?.value || '') : '';

    items = allItems.filter((item) => {
      if (activeYear === NO_DATE_VALUE) {
        if (extractYear(item.data)) return false;
      } else if (activeYear && extractYear(item.data) !== activeYear) {
        return false;
      }
      if (activeStatus && normalizeText(getFieldValue(item, 'status_melhoria') || '') !== activeStatus) {
        return false;
      }
      if (isSqeList) {
        const matchesAll = activeFilters.every((filter) => {
          const definition = getFieldDefinition(filter.key);
          const fieldValue = formatFieldValue(definition, getFieldValue(item, filter.key));
          return normalizeText(fieldValue) === normalizeText(filter.value);
        });
        if (!matchesAll) return false;
      } else if (activeField && activeValue) {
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

    if (isSqeList) {
      items = sortItems(items);
      if (pendingPage) {
        currentPage = pendingPage;
        pendingPage = 0;
      } else if (!options.keepPage) {
        currentPage = 1;
      }
    } else {
      currentPage = 1;
    }
    updateSearchClearState();
    updateFilterBadge();
    updateResultsCount();
    if (isSqeList) {
      renderChips();
      renderStatusLegend();
    }
    renderTable();
    saveViewState();
  }

  function renderTabs() {
    if (!tabs) return;
    tabs.innerHTML = '';
    tabs.className = isSqeList ? 'lm-brand-tabs' : 'flex gap-2 mb-6';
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
        if (isSqeList && brand !== currentBrand) {
          // Filtros por valor dependem da marca; busca, ano e status permanecem.
          activeFilters = [];
          pendingPage = 0;
        }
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
    if (status.includes('reject') || status.includes('atrasado') || status.includes('re-cobrar') || status.includes('re cobrar') || status.includes('erro')) return 'badge-error';
    if (status.includes('return') || status.includes('para enviar')) return 'badge-warning';
    if (status.includes('enviado')) return 'badge-info';
    if (status.includes('validacao')) return 'badge-primary';
    if (status.includes('cancelado') || status.includes('improcedente')) return 'badge-neutral';
    return 'badge-ghost';
  }

  function statusFieldKey() {
    return kind === 'reposicao' ? 'status_dms' : 'status_melhoria';
  }

  function rowStatusTone(item) {
    const value = getFieldValue(item, statusFieldKey());
    if (!String(value || '').trim()) return '';
    const tone = sqeStatusClass(value).replace('badge-', '');
    return STATUS_TONES.includes(tone) ? tone : '';
  }

  function renderStatusLegend() {
    if (!legendEl) return;
    const counts = new Map();
    items.forEach((item) => {
      const label = String(getFieldValue(item, statusFieldKey()) || '').trim();
      if (!label) return;
      const entry = counts.get(label) || { label, count: 0, tone: rowStatusTone(item) };
      entry.count += 1;
      counts.set(label, entry);
    });
    const entries = Array.from(counts.values()).sort((a, b) => b.count - a.count);
    legendEl.innerHTML = entries.map((entry) => `
      <button type="button" class="lm-legend-item" data-legend-status="${escapeHtml(entry.label)}" title="Filtrar por ${escapeHtml(entry.label)}">
        <span class="lm-legend-dot lm-tone-${escapeHtml(entry.tone || 'none')}" aria-hidden="true"></span>${escapeHtml(entry.label)}<strong>${entry.count}</strong>
      </button>`).join('');
  }

  // ---------- Ordenação (SQE) ----------
  function sortValue(field, item) {
    const value = getFieldValue(item, field.key);
    if (field.type === 'date') {
      const parsed = parseDateValue(formatDisplayDate(value));
      return parsed ? parsed.getTime() : null;
    }
    if (field.type === 'integer' || field.key === 'qtde') {
      const raw = String(value == null ? '' : value).trim();
      const number = Number(raw);
      return raw === '' || Number.isNaN(number) ? null : number;
    }
    const text = String(value == null ? '' : value).trim();
    return text || null;
  }

  function sortItems(list) {
    if (!sortState.key || !sortState.dir) return list;
    const field = getTableFields().find((entry) => entry.key === sortState.key);
    if (!field) return list;
    const direction = sortState.dir === 'desc' ? -1 : 1;
    return list
      .map((item, index) => ({ item, index, value: sortValue(field, item) }))
      .sort((a, b) => {
        if (a.value === null && b.value === null) return a.index - b.index;
        if (a.value === null) return 1;
        if (b.value === null) return -1;
        const result = typeof a.value === 'number' && typeof b.value === 'number'
          ? a.value - b.value
          : String(a.value).localeCompare(String(b.value), 'pt-BR', { numeric: true, sensitivity: 'base' });
        return result === 0 ? a.index - b.index : result * direction;
      })
      .map((entry) => entry.item);
  }

  function toggleSort(key) {
    if (sortState.key !== key) sortState = { key, dir: 'asc' };
    else if (sortState.dir === 'asc') sortState = { key, dir: 'desc' };
    else sortState = { key: '', dir: '' };
    applyClientFilters({ keepPage: true });
  }

  // ---------- Filtros ativos em chips (SQE) ----------
  function filterLabel(key) {
    const field = getFieldDefinition(key);
    return field ? (field.label || key) : key;
  }

  function renderChips() {
    if (!chipsEl) return;
    const chips = [];
    const query = String(searchInput?.value || '').trim();
    if (query) chips.push({ type: 'search', label: `Busca: ${query}` });
    if (useImprovementFilters && yearFilter && yearFilter.value) {
      chips.push({ type: 'year', label: `Ano: ${yearFilter.value === NO_DATE_VALUE ? 'Sem data' : yearFilter.value}` });
    }
    if (useImprovementFilters && statusFilter && statusFilter.value) {
      chips.push({ type: 'status', label: `Status: ${statusFilter.value}` });
    }
    activeFilters.forEach((filter, index) => {
      chips.push({ type: 'filter', index, label: `${filterLabel(filter.key)}: ${filter.value}` });
    });
    chipsEl.classList.toggle('hidden', chips.length === 0);
    chipsEl.innerHTML = chips.map((chip) => `
      <button type="button" class="lm-chip" data-chip-type="${chip.type}" data-chip-index="${chip.index == null ? '' : chip.index}" aria-label="Remover filtro ${escapeHtml(chip.label)}" title="Remover filtro">
        <span>${escapeHtml(chip.label)}</span><i class="bi bi-x" aria-hidden="true"></i>
      </button>`).join('')
      + (chips.length ? '<button type="button" class="lm-chip-clear" data-chip-type="all">Limpar tudo</button>' : '');
  }

  function removeChip(type, index) {
    if (type === 'search' && searchInput) searchInput.value = '';
    if (type === 'year' && yearFilter) yearFilter.value = '';
    if (type === 'status' && statusFilter) statusFilter.value = '';
    if (type === 'filter') activeFilters.splice(Number(index), 1);
    if (type === 'all') {
      if (searchInput) searchInput.value = '';
      if (yearFilter) yearFilter.value = '';
      if (statusFilter) statusFilter.value = '';
      activeFilters = [];
    }
    applyClientFilters();
  }

  function addActiveFilter(key, value) {
    if (!key || !String(value || '').trim()) return false;
    activeFilters = activeFilters.filter((filter) => filter.key !== key);
    activeFilters.push({ key, value: String(value).trim() });
    return true;
  }

  // ---------- Visão lembrada (SQE) ----------
  function readViewState() {
    if (!isSqeList || !stateKey) return null;
    const params = new URLSearchParams(window.location.search);
    const known = ['marca', 'q', 'ano', 'status', 'f', 'ordem', 'pp', 'pg'];
    if (known.some((key) => params.has(key))) {
      let filtersFromUrl = [];
      try { filtersFromUrl = JSON.parse(params.get('f') || '[]'); } catch (error) { filtersFromUrl = []; }
      const [sortKey, sortDir] = String(params.get('ordem') || '').split(':');
      return {
        marca: params.get('marca'),
        q: params.get('q') || '',
        ano: params.has('ano') ? params.get('ano') : null,
        status: params.get('status') || '',
        f: filtersFromUrl,
        sort: { key: sortKey || '', dir: sortDir || '' },
        pp: Number(params.get('pp') || 0),
        pg: Number(params.get('pg') || 0),
      };
    }
    try {
      const saved = JSON.parse(window.localStorage.getItem(stateKey) || 'null');
      return saved && typeof saved === 'object' ? saved : null;
    } catch (error) {
      return null;
    }
  }

  function applyViewState(state) {
    if (!state) return;
    if (state.marca && brands.includes(state.marca)) currentBrand = state.marca;
    if (searchInput && state.q) searchInput.value = String(state.q);
    if (Array.isArray(state.f)) {
      activeFilters = state.f
        .filter((filter) => filter && typeof filter.key === 'string' && typeof filter.value === 'string')
        .filter((filter) => getFilterableFields().some((field) => field.key === filter.key));
    }
    if (state.sort && typeof state.sort.key === 'string' && ['asc', 'desc'].includes(state.sort.dir)) {
      sortState = { key: state.sort.key, dir: state.sort.dir };
    }
    if ([25, 50, 100].includes(Number(state.pp))) {
      pageSize = Number(state.pp);
      if (pageSizeSelect) pageSizeSelect.value = String(pageSize);
    }
    if (Number(state.pg) > 1) pendingPage = Number(state.pg);
    if (state.ano !== null && state.ano !== undefined) initialYear = String(state.ano);
    if (state.status) initialStatus = String(state.status);
  }

  function saveViewState() {
    if (!isSqeList || !stateKey) return;
    const state = {
      marca: currentBrand,
      q: String(searchInput?.value || '').trim(),
      ano: useImprovementFilters && yearFilter ? String(yearFilter.value || '') : null,
      status: useImprovementFilters && statusFilter ? String(statusFilter.value || '') : '',
      f: activeFilters,
      sort: sortState,
      pp: pageSize,
      pg: currentPage,
    };
    try { window.localStorage.setItem(stateKey, JSON.stringify(state)); } catch (error) { /* armazenamento indisponível */ }
    // Preserva parâmetros que não pertencem à visão (links de outras telas).
    const params = new URLSearchParams(window.location.search);
    ['marca', 'q', 'ano', 'status', 'f', 'ordem', 'pp', 'pg'].forEach((key) => params.delete(key));
    params.set('marca', state.marca);
    if (state.q) params.set('q', state.q);
    if (state.ano !== null && state.ano !== defaultFilterYear) params.set('ano', state.ano);
    if (state.status) params.set('status', state.status);
    if (state.f.length) params.set('f', JSON.stringify(state.f));
    if (state.sort.key) params.set('ordem', `${state.sort.key}:${state.sort.dir}`);
    if (state.pp !== 50) params.set('pp', String(state.pp));
    if (state.pg > 1) params.set('pg', String(state.pg));
    const nextUrl = `${window.location.pathname}?${params.toString()}`;
    if (nextUrl !== `${window.location.pathname}${window.location.search}`) {
      window.history.replaceState(window.history.state, '', nextUrl);
    }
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
      if (isSqeList) {
        const active = sortState.key === field.key ? sortState.dir : '';
        const ariaSort = active === 'asc' ? 'ascending' : active === 'desc' ? 'descending' : 'none';
        const icon = active === 'asc' ? 'bi-sort-up' : active === 'desc' ? 'bi-sort-down' : 'bi-arrow-down-up';
        return `<th data-field="${escapeHtml(field.key)}" aria-sort="${ariaSort}"><button type="button" class="lm-sort${active ? ' is-active' : ''}" data-sort-key="${escapeHtml(field.key)}" title="Ordenar por ${escapeHtml(field.label)}"><span>${escapeHtml(field.label)}</span><i class="bi ${icon}" aria-hidden="true"></i></button></th>`;
      }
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
      const tone = isSqeList ? rowStatusTone(item) : '';
      return `
        <tr class="lm-data-row hover:bg-base-200/50 transition-colors${tone ? ` lm-row-tone lm-tone-${tone}` : ''}">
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
      document.querySelectorAll('#lm-form-grid textarea.lm-autogrow').forEach(autoGrow);
    } catch (error) {
      statusInput.value = dmsValue ? 'ENVIADO' : 'PARA ENVIAR';
      feedbackInput.value = '';
    }
  }

  // ---------- Edição em cards (SQE) ----------
  const EDIT_SECTIONS = {
    melhoria: [
      { title: 'Acompanhamento', icon: 'bi-envelope-paper', keys: ['status_melhoria', 'data_email', 'resposta_email'] },
      { title: 'Respostas do fornecedor', icon: 'bi-chat-left-text', keys: ['causa_raiz', 'acoes_contencao', 'acoes_definitivas', 'breakpoint', 'observacoes'], wide: true },
    ],
    reposicao: [
      { title: 'DMS do fornecedor', icon: 'bi-receipt', keys: ['dms'] },
      { title: 'Resultado calculado', icon: 'bi-cpu', keys: ['status_dms', 'feedback'], note: 'Definido automaticamente a partir do DMS (regras de fornecedor e valores manuais).' },
    ],
  };
  const editSummary = (() => {
    if (!isSqeList || !modal) return null;
    modal.querySelector('.modal-box')?.classList.add('lm-sqe-detail', 'lm-sqe-edit');
    const holder = document.createElement('div');
    holder.id = 'lm-edit-summary';
    holder.className = 'lm-detail-summary';
    formGrid?.parentNode?.insertBefore(holder, validationBox || formGrid);
    return holder;
  })();
  let editSnapshot = '';
  let closingConfirmed = false;

  function toIsoDate(value) {
    const parsed = parseDateValue(value);
    if (!parsed) return '';
    const pad = (number) => String(number).padStart(2, '0');
    return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}`;
  }

  function buildFieldControlSqe(field, value) {
    const raw = value == null ? '' : String(value);
    let effectiveField = field;
    let effectiveValue = raw;
    if (field.type === 'date' && raw.trim()) {
      const iso = toIsoDate(raw);
      // Data em formato desconhecido: edita como texto para não apagar o valor salvo.
      if (iso) effectiveValue = iso;
      else effectiveField = { ...field, type: 'text' };
    }
    const wrapper = buildFieldControl(effectiveField, effectiveValue, true);
    const control = wrapper.querySelector('input, select, textarea');
    wrapper.classList.remove('md:col-span-2');
    wrapper.classList.add('lm-edit-field');
    if (field.type === 'textarea') wrapper.classList.add('is-wide');
    if (control && control.tagName === 'SELECT' && raw.trim() && !Array.from(control.options).some((option) => option.value === raw)) {
      // Status atual fora da lista de opções: mantém o valor para não apagá-lo ao salvar.
      const current = document.createElement('option');
      current.value = raw;
      current.textContent = `${raw} (atual)`;
      control.appendChild(current);
      control.value = raw;
    }
    if (control && control.tagName === 'TEXTAREA') {
      control.rows = 3;
      control.classList.add('lm-autogrow');
      const counter = document.createElement('span');
      counter.className = 'lm-char-count';
      counter.setAttribute('aria-hidden', 'true');
      wrapper.appendChild(counter);
    }
    if (control && control.disabled) wrapper.classList.add('is-locked');
    return wrapper;
  }

  function autoGrow(textarea) {
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight + 2, 320)}px`;
    const counter = textarea.parentElement?.querySelector('.lm-char-count');
    if (counter) counter.textContent = `${textarea.value.length} caracteres`;
  }

  function editFormState() {
    const state = {};
    formGrid?.querySelectorAll('input, select, textarea').forEach((control) => {
      if (!control.disabled) state[control.id] = control.value;
    });
    return JSON.stringify(state);
  }

  function isEditDirty() {
    return Boolean(editSnapshot) && editFormState() !== editSnapshot;
  }

  function updateEditState() {
    if (!isSqeList || !btnSave) return;
    const dirty = isEditDirty();
    btnSave.disabled = !dirty;
    btnSave.title = dirty ? 'Salvar alterações (Ctrl+Enter)' : 'Nenhuma alteração para salvar';
    const hint = document.getElementById('lm-edit-dirty');
    if (hint) hint.textContent = dirty ? 'Alterações não salvas' : 'Sem alterações';
    if (hint) hint.classList.toggle('is-dirty', dirty);
    updateMelhoriaHints();
  }

  function updateMelhoriaHints() {
    if (kind !== 'melhoria') return;
    const statusField = document.getElementById('lm-field-status_melhoria');
    const sent = document.getElementById('lm-field-data_email')?.value || '';
    const answered = document.getElementById('lm-field-resposta_email')?.value || '';
    const statusHint = document.getElementById('lm-hint-status');
    const dateHint = document.getElementById('lm-hint-dates');
    if (statusHint && statusField) {
      const preview = getEffectiveMelhoriaStatus({ bqr: editingItem?.bqr, status_melhoria: statusField.value, data_email: sent, resposta_email: answered });
      const days = sent && !answered ? diffDaysFromToday(sent) : null;
      statusHint.innerHTML = preview === 'Atrasado' && preview !== statusField.value
        ? `<i class="bi bi-exclamation-triangle" aria-hidden="true"></i>Na lista aparecerá como <strong>Atrasado</strong>: e-mail sem resposta há ${days} dias.`
        : '';
    }
    if (dateHint) {
      const sentDate = parseDateValue(sent);
      const answerDate = parseDateValue(answered);
      dateHint.innerHTML = sentDate && answerDate && answerDate < sentDate
        ? '<i class="bi bi-exclamation-circle" aria-hidden="true"></i>A resposta está anterior à data do e-mail. Confira as datas.'
        : '';
    }
  }

  function openModalSqe(item) {
    const sections = EDIT_SECTIONS[kind] || [];
    let fieldsToRender = fields.filter((field) => field.edit_existing === true);
    if (kind === 'reposicao') {
      fieldsToRender = fields.filter((field) => field.edit_existing === true || ['status_dms', 'feedback'].includes(field.key));
    }
    const used = new Set();
    formGrid.className = 'lm-edit-grid';
    formGrid.innerHTML = '';
    const buildSection = (section, sectionFields) => {
      const card = document.createElement('section');
      card.className = `lm-detail-card${section.wide ? ' is-wide' : ''}`;
      card.innerHTML = `<header><i class="bi ${escapeHtml(section.icon)}" aria-hidden="true"></i><h4>${escapeHtml(section.title)}</h4></header>${section.note ? `<p class="lm-edit-note">${escapeHtml(section.note)}</p>` : ''}`;
      const body = document.createElement('div');
      body.className = 'lm-edit-fields';
      sectionFields.forEach((field) => {
        used.add(field.key);
        body.appendChild(buildFieldControlSqe(field, item[field.key]));
      });
      card.appendChild(body);
      if (section.keys.includes('status_melhoria')) {
        card.insertAdjacentHTML('beforeend', '<p class="lm-edit-hint" id="lm-hint-status" aria-live="polite"></p><p class="lm-edit-hint is-warning" id="lm-hint-dates" aria-live="polite"></p>');
      }
      formGrid.appendChild(card);
    };
    sections.forEach((section) => {
      const sectionFields = section.keys.map((key) => fieldsToRender.find((field) => field.key === key)).filter(Boolean);
      if (sectionFields.length) buildSection(section, sectionFields);
    });
    const remaining = fieldsToRender.filter((field) => !used.has(field.key));
    if (remaining.length) buildSection({ title: 'Outros campos', icon: 'bi-ui-checks', keys: [], wide: true }, remaining);

    if (modalTitle) modalTitle.textContent = item.bqr ? `Editar ${item.bqr}` : 'Editar registro';
    if (editSummary) {
      const summary = summaryMarkup({}, item);
      editSummary.className = summary.className;
      editSummary.innerHTML = summary.html;
    }
    formGrid.querySelectorAll('textarea.lm-autogrow').forEach(autoGrow);
    editSnapshot = editFormState();
    closingConfirmed = false;
    updateEditState();
  }

  function openModal(item) {
    if (readOnly) return;
    editingItem = item || null;
    clearValidation();
    if (modalTitle) modalTitle.textContent = item ? 'Editar Registro' : 'Novo Registro';
    if (modalSubtitle) {
      modalSubtitle.textContent = item && item.bqr ? `BQR: ${item.bqr}` : `Marca ativa: ${currentBrand}`;
    }
    if (formGrid && isSqeList && item) {
      openModalSqe(item);
    } else if (formGrid) {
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
    if (isSqeList && item) {
      const firstEditable = formGrid?.querySelector('input:not([disabled]), select:not([disabled]), textarea:not([disabled])');
      firstEditable?.focus();
    }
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

  async function refresh(options = {}) {
    if (!dataUrl) return;
    const url = new URL(dataUrl, window.location.origin);
    url.searchParams.set('marca', currentBrand);
    if (options.sync === true) url.searchParams.set('sync', '1');
    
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
      }
      if (!useImprovementFilters || isSqeList) {
        populateFilterFieldOptions();
        populateFilterValueOptions();
      }
      applyClientFilters({ keepPage: options.keepPage === true });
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
      editSnapshot = '';
      closingConfirmed = true;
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
    renderDetailSummarySqe({}, masterItem);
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
      renderDetailSummarySqe(item, masterItem);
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

  async function deleteRow(rowId, bqr) {
    if (!rowId) return;
    const label = bqr ? `o registro do BQR ${bqr}` : 'este registro';
    const confirmed = await confirmAction(`Excluir ${label} da lista mestra? Esta ação não pode ser desfeita.`);
    if (!confirmed) return;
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

  if (btnRefresh) btnRefresh.addEventListener('click', () => refresh({ sync: true }));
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
        deleteRow(Number(deleteButton.dataset.rowId || 0), String(deleteButton.dataset.bqr || ''));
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
      if (!isSqeList) applyClientFilters();
    });
  }

  if (filterValue) {
    filterValue.addEventListener('change', () => {
      if (!isSqeList) applyClientFilters();
    });
  }

  yearFilter?.addEventListener('change', applyClientFilters);
  statusFilter?.addEventListener('change', applyClientFilters);

  pageSizeSelect?.addEventListener('change', () => {
    const selectedSize = Number(pageSizeSelect.value || 50);
    pageSize = [25, 50, 100].includes(selectedSize) ? selectedSize : 50;
    currentPage = 1;
    renderTable();
    saveViewState();
  });

  pagePrev?.addEventListener('click', () => {
    if (currentPage <= 1) return;
    currentPage -= 1;
    renderTable();
    saveViewState();
  });

  pageNext?.addEventListener('click', () => {
    const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
    if (currentPage >= totalPages) return;
    currentPage += 1;
    renderTable();
    saveViewState();
  });

  if (filterClear) {
    filterClear.addEventListener('click', () => {
      if (isSqeList) activeFilters = [];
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
      if (isSqeList) {
        const added = addActiveFilter(String(filterField?.value || ''), String(filterValue?.value || ''));
        if (filterField) filterField.value = '';
        populateFilterValueOptions();
        if (added) applyClientFilters();
      }
      closeFilterPanel();
    });
  }

  if (isSqeList && head) {
    head.addEventListener('click', (event) => {
      const sortButton = event.target.closest('.lm-sort');
      if (sortButton) toggleSort(String(sortButton.dataset.sortKey || ''));
    });
  }

  chipsEl?.addEventListener('click', (event) => {
    const chip = event.target.closest('[data-chip-type]');
    if (chip) removeChip(chip.dataset.chipType, chip.dataset.chipIndex);
  });

  legendEl?.addEventListener('click', (event) => {
    const entry = event.target.closest('[data-legend-status]');
    if (!entry) return;
    const status = String(entry.dataset.legendStatus || '');
    if (useImprovementFilters && statusFilter && kind === 'melhoria') {
      statusFilter.value = status;
    } else {
      addActiveFilter(statusFieldKey(), status);
    }
    applyClientFilters();
  });

  if (isSqeList && modal && formGrid) {
    formGrid.addEventListener('input', (event) => {
      if (event.target.matches('textarea.lm-autogrow')) autoGrow(event.target);
      updateEditState();
    });
    formGrid.addEventListener('change', updateEditState);

    const confirmDiscard = async () => {
      if (closingConfirmed || !isEditDirty()) return true;
      return confirmAction('Descartar as alterações não salvas deste registro?');
    };
    const closeEditModal = () => {
      closingConfirmed = true;
      editSnapshot = '';
      modal.close();
    };
    modal.addEventListener('cancel', async (event) => {
      if (closingConfirmed || !isEditDirty()) return;
      event.preventDefault();
      if (await confirmDiscard()) closeEditModal();
    });
    modal.addEventListener('click', async (event) => {
      const closer = event.target.closest('form[method="dialog"] button');
      if (!closer || closingConfirmed || !isEditDirty()) return;
      event.preventDefault();
      if (await confirmDiscard()) closeEditModal();
    }, true);
    modal.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && btnSave && !btnSave.disabled) {
        event.preventDefault();
        saveCurrent();
      }
    });
    const footer = btnSave?.parentElement;
    if (footer && !document.getElementById('lm-edit-dirty')) {
      footer.insertAdjacentHTML('afterbegin', '<span id="lm-edit-dirty" class="lm-edit-dirty" aria-live="polite">Sem alterações</span>');
    }
  }

  detailModal?.addEventListener('click', async (event) => {
    const copy = event.target.closest('[data-copy]');
    if (!copy) return;
    try {
      await copyText(copy.dataset.copy || '');
      showToast('success', 'Copiado para a área de transferência.');
    } catch (error) {
      showToast('error', 'Não foi possível copiar.');
    }
  });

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

  applyViewState(readViewState());
  renderTabs();
  if (!useImprovementFilters || isSqeList) {
    populateFilterFieldOptions();
    populateFilterValueOptions();
  }
  updateSearchClearState();
  updateFilterBadge();
  updateResultsCount();
  refresh();
});
