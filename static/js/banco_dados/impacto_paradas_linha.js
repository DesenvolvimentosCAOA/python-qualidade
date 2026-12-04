(function () {
  const root = document.getElementById('impacto-paradas-root');
  if (!root) return;

  const urls = {
    data: root.dataset.dataUrl || '',
    upload: root.dataset.uploadUrl || '',
    jobParts: root.dataset.jobPartsUrl || '',
    improvementBqrs: root.dataset.improvementBqrsUrl || '',
    updateTemplate: root.dataset.updateUrlTemplate || '',
    deleteTemplate: root.dataset.deleteUrlTemplate || '',
  };

  const columns = Array.from(document.querySelectorAll('[data-paradas-field]')).map((input) => input.dataset.paradasField);
  const state = {
    page: 1,
    pages: 1,
    perPage: 25,
    total: 0,
    grandTotal: 0,
    editingId: 0,
    filtersOpen: false,
    searchTimer: null,
    items: [],
    summary: { quantity: 0, validated: 0, treated_percent: 0, hours: '000:00:00' },
    parts: { items: [], total: 0, page: 1, pages: 1, perPage: 24, version: '', query: '', loadId: 0 },
    bqrs: { items: [], total: 0, query: '', loadId: 0, manual: false, limit: 0 },
    bqrManual: false,
  };

  const els = {
    table: document.getElementById('paradas-table'),
    quantity: document.getElementById('paradas-quantity'),
    validated: document.getElementById('paradas-validated'),
    treatedPercent: document.getElementById('paradas-treated-percent'),
    hours: document.getElementById('paradas-hours'),
    pageMeta: document.getElementById('paradas-page-meta'),
    pageLabel: document.getElementById('paradas-page-label'),
    prev: document.getElementById('paradas-prev'),
    next: document.getElementById('paradas-next'),
    perPage: document.getElementById('paradas-per-page'),
    refresh: document.getElementById('paradas-refresh'),
    feedback: document.getElementById('paradas-feedback'),
    filterPanel: document.getElementById('paradas-filter-panel'),
    filterToggle: document.getElementById('paradas-filter-toggle'),
    filterCount: document.getElementById('paradas-filter-count'),
    clearFilters: document.getElementById('paradas-clear-filters'),
    search: document.getElementById('paradas-search'),
    dateStart: document.getElementById('paradas-date-start'),
    dateEnd: document.getElementById('paradas-date-end'),
    newBtn: document.getElementById('paradas-new'),
    uploadOpen: document.getElementById('paradas-upload-open'),
    uploadModal: document.getElementById('paradas-upload-modal'),
    uploadFile: document.getElementById('paradas-upload-file'),
    uploadFileName: document.getElementById('paradas-upload-file-name'),
    uploadSubmit: document.getElementById('paradas-upload-submit'),
    uploadFeedback: document.getElementById('paradas-upload-feedback'),
    modal: document.getElementById('paradas-modal'),
    modalEyebrow: document.getElementById('paradas-modal-eyebrow'),
    modalTitle: document.getElementById('paradas-modal-title'),
    modalSubtitle: document.getElementById('paradas-modal-subtitle'),
    modalFeedback: document.getElementById('paradas-modal-feedback'),
    save: document.getElementById('paradas-save'),
    delete: document.getElementById('paradas-delete'),
    form: document.getElementById('paradas-form'),
    disposition: document.getElementById('paradas-disposition'),
    editVersionField: document.getElementById('paradas-version-field'),
    editVersion: document.getElementById('paradas-edit-version'),
    ownerFields: document.getElementById('paradas-owner-fields'),
    responsibleBuilding: document.getElementById('paradas-responsible-building'),
    partOpen: document.getElementById('paradas-part-open'),
    partValue: document.getElementById('paradas-part-value'),
    partNameValue: document.getElementById('paradas-part-name-value'),
    partNameDisplay: document.querySelector('[data-paradas-part-name-display]'),
    bqrOpen: document.getElementById('paradas-bqr-open'),
    bqrManual: document.getElementById('paradas-bqr-manual'),
    bqrHint: document.getElementById('paradas-bqr-hint'),
    bqrTitle: document.getElementById('paradas-bqr-title'),
    bqrValue: document.getElementById('paradas-bqr-value'),
    improvementFields: document.getElementById('paradas-improvement-fields'),
    partModal: document.getElementById('paradas-part-modal'),
    partContext: document.getElementById('paradas-part-context'),
    partVersion: document.getElementById('paradas-part-version'),
    partSearch: document.getElementById('paradas-part-search'),
    partResults: document.getElementById('paradas-part-results'),
    partPageMeta: document.getElementById('paradas-part-page-meta'),
    partPrev: document.getElementById('paradas-part-prev'),
    partNext: document.getElementById('paradas-part-next'),
    partClear: document.getElementById('paradas-part-clear'),
    bqrModal: document.getElementById('paradas-bqr-modal'),
    bqrContext: document.getElementById('paradas-bqr-context'),
    bqrSearch: document.getElementById('paradas-bqr-search'),
    bqrResults: document.getElementById('paradas-bqr-results'),
    bqrResultsMeta: document.getElementById('paradas-bqr-results-meta'),
    bqrClear: document.getElementById('paradas-bqr-clear'),
  };

  const filterSelects = Array.from(document.querySelectorAll('[data-paradas-filter]'));
  const fieldInputs = Array.from(document.querySelectorAll('[data-paradas-field]'));
  const modalGroups = Array.from(document.querySelectorAll('[data-paradas-edit-group]'));

  function safeText(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtNumber(value) {
    try {
      return new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
    } catch (_error) {
      return String(value || 0);
    }
  }

  function normalizeText(value) {
    return String(value == null ? '' : value).trim();
  }

  function emptyText(value) {
    return normalizeText(value) || '-';
  }

  function columnLabel(column) {
    const labels = {
      Descricao: 'Descrição do Problema',
      Part_Number: 'Part Number',
      Part_Name: 'Part Name',
      Status_Melhoria: 'Status Melhoria',
    };
    return labels[column] || column;
  }

  function compactKey(value) {
    return normalizeText(value)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '');
  }

  function toDateInput(value) {
    const text = normalizeText(value);
    const br = text.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
    if (br) return `${br[3]}-${br[2]}-${br[1]}`;
    const iso = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    return iso ? `${iso[1]}-${iso[2]}-${iso[3]}` : '';
  }

  function setFeedback(target, message, type) {
    if (!target) return;
    if (!message) {
      target.className = 'hidden alert';
      target.textContent = '';
      return;
    }
    const tone = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    target.className = `alert ${tone}`;
    target.textContent = message;
  }

  async function requestJson(url, options = {}) {
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    if (!(options.body instanceof FormData) && options.body != null) headers['Content-Type'] = 'application/json';
    const response = await fetch(url, { credentials: 'same-origin', ...options, headers });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload || payload.ok === false) {
      throw new Error(payload?.error || `Falha na operação (${response.status}).`);
    }
    return payload;
  }

  function notify(kind, message) {
    if (typeof window.showToast === 'function') {
      window.showToast(kind, message);
      return;
    }
    window.alert(message);
  }

  function field(column) {
    return fieldInputs.find((input) => input.dataset.paradasField === column) || null;
  }

  function setPart(partNumber, partName = '', resetBqr = true) {
    const part = normalizeText(partNumber);
    const name = normalizeText(partName);
    const previous = normalizeText(field('Part_Number')?.value);
    if (field('Part_Number')) field('Part_Number').value = part;
    if (field('Part_Name')) field('Part_Name').value = name;
    if (els.partNameDisplay) els.partNameDisplay.value = name;
    if (els.partValue) {
      els.partValue.textContent = part || 'Nenhum selecionado';
      els.partValue.classList.toggle('text-base-content/60', !part);
      els.partValue.classList.toggle('font-semibold', !!part);
    }
    if (els.partNameValue) els.partNameValue.textContent = name;
    if (els.bqrOpen) els.bqrOpen.disabled = !part;
    if (resetBqr && previous !== part && normalizeText(els.disposition?.value) === 'melhoria') {
      setBqr('', '', '');
    }
  }

  function setBqr(bqr, status, bp, manual = false) {
    const normalizedBqr = normalizeText(bqr);
    // Seleção manual: o backend aceita qualquer BQR das listas de melhoria (manual_bqr no payload).
    state.bqrManual = Boolean(manual && normalizedBqr);
    if (els.bqrHint) {
      els.bqrHint.textContent = state.bqrManual
        ? 'Melhoria selecionada manualmente (pode ser de outro Part Number).'
        : 'Somente melhorias do Part Number selecionado.';
      els.bqrHint.classList.toggle('text-warning', state.bqrManual);
    }
    if (field('BQR')) field('BQR').value = normalizedBqr;
    if (field('Status_Melhoria')) field('Status_Melhoria').value = normalizeText(status);
    if (field('BP')) field('BP').value = normalizeText(bp);
    if (els.bqrValue) {
      els.bqrValue.textContent = normalizedBqr || 'Nenhum selecionado';
      els.bqrValue.classList.toggle('text-base-content/60', !normalizedBqr);
      els.bqrValue.classList.toggle('font-semibold', !!normalizedBqr);
    }
  }

  function inferDisposition(bqr, status) {
    const bqrKey = compactKey(bqr);
    const statusKey = compactKey(status);
    if (bqrKey === 'improcedente' || statusKey === 'improcedente') return 'improcedente';
    if (bqrKey === 'outroresponsavel' || statusKey === 'problemaprocesso') return 'outro_responsavel';
    if (bqrKey === 'falhapontual' || statusKey === 'semtratativa') return 'falha_pontual';
    return bqrKey ? 'melhoria' : '';
  }

  function applyDisposition(disposition, preserveValues = false) {
    const value = normalizeText(disposition);
    if (els.disposition) els.disposition.value = value;
    field('BQR')?.closest('label')?.classList.toggle('hidden', value !== 'melhoria');
    els.editVersionField?.classList.toggle('hidden', value !== 'melhoria');
    els.ownerFields?.classList.toggle('hidden', value !== 'outro_responsavel');
    updatePartButtonState();
    if (preserveValues) return;
    if (els.responsibleBuilding && value !== 'outro_responsavel') els.responsibleBuilding.value = '';
    if (value === 'improcedente') setBqr('Improcedente', 'Improcedente', '');
    else if (value === 'outro_responsavel') setBqr('Outro Responsável', 'Problema Processo', els.responsibleBuilding?.value || '');
    else if (value === 'falha_pontual') setBqr('Falha Pontual', 'Sem Tratativa', '');
    else setBqr('', '', '');
  }

  function versionFromModel(value) {
    const model = compactKey(value);
    if (model.includes('tiggo5') || model.includes('t19')) return 'T19';
    if (model.includes('tiggo7') || model.includes('t1e')) return 'T1E';
    if (model.includes('tiggo8') || model.includes('t18')) return 'T18';
    if (model.includes('unit') || model.includes('s202')) return 'S202';
    if (model.includes('cs75') || model.includes('c928')) return 'C928';
    if (model.includes('cs55') || model.includes('c655')) return 'C655';
    return '';
  }

  function setModalMode(mode) {
    const editing = mode === 'edit';
    const orderByColumn = {
      Part_Number: 20,
      Part_Name: 30,
      BQR: 30,
      Status_Melhoria: 40,
      BP: 50,
    };
    modalGroups.forEach((element) => {
      const group = element.dataset.paradasEditGroup;
      element.classList.toggle('hidden', editing && group === 'operational');
      const input = element.querySelector('[data-paradas-field]');
      const column = input?.dataset.paradasField || '';
      if (column === 'Part_Name') element.classList.toggle('hidden', editing);
      element.style.order = editing ? String(orderByColumn[column] || 40) : '';
    });
    const isImprovement = normalizeText(els.disposition?.value) === 'melhoria';
    const isOwner = normalizeText(els.disposition?.value) === 'outro_responsavel';
    const dispositionLabel = els.disposition?.closest('label');
    if (dispositionLabel) dispositionLabel.style.order = editing ? '90' : '';
    if (els.editVersionField) els.editVersionField.style.order = editing ? '10' : '';
    if (els.ownerFields) els.ownerFields.style.order = editing ? '70' : '';
    els.editVersionField?.classList.toggle('hidden', !isImprovement);
    field('BQR')?.closest('label')?.classList.toggle('hidden', !isImprovement);
    els.ownerFields?.classList.toggle('hidden', !isOwner);
    if (els.delete) els.delete.classList.toggle('hidden', !editing);
    if (els.modal) {
      els.modal.querySelector('.modal-box')?.classList.toggle('max-w-2xl', editing);
      els.modal.querySelector('.modal-box')?.classList.toggle('max-w-5xl', !editing);
    }
    els.form?.classList.toggle('xl:grid-cols-3', !editing);
  }

  function selectedVersion() {
    return normalizeText(els.editVersion?.value || state.parts.version);
  }

  function updatePartButtonState() {
    if (els.partOpen) {
      els.partOpen.disabled = normalizeText(els.disposition?.value) === 'melhoria' && !selectedVersion();
    }
  }

  function statusClass(value) {
    const key = compactKey(value);
    if (key.includes('concl') || key.includes('finaliz')) return 'badge-success';
    if (key.includes('andamento') || key.includes('abert')) return 'badge-info';
    if (key.includes('pend')) return 'badge-warning';
    if (key.includes('cancel') || key.includes('atras')) return 'badge-error';
    return 'badge-ghost';
  }

  function turnoClass(value) {
    const key = compactKey(value);
    if (key.startsWith('1')) return 'badge-success';
    if (key.startsWith('2')) return 'badge-info';
    if (key.startsWith('3')) return 'badge-error';
    return 'badge-ghost';
  }

  function improvementStatusTone(value) {
    const key = compactKey(value);
    const tones = {
      concluido: {
        row: 'bg-emerald-50/90 hover:bg-emerald-100/90',
        badge: 'border-emerald-300 bg-emerald-100 text-emerald-800',
      },
      improcedente: {
        row: 'bg-orange-50/90 hover:bg-orange-100/90',
        badge: 'border-orange-300 bg-orange-100 text-orange-800',
      },
      problemaprocesso: {
        row: 'bg-yellow-50/90 hover:bg-yellow-100/90',
        badge: 'border-yellow-300 bg-yellow-100 text-yellow-800',
      },
      semtratativa: {
        row: 'bg-gray-100/90 hover:bg-gray-200/90',
        badge: 'border-gray-300 bg-gray-200 text-gray-700',
      },
      validacaobp: {
        row: 'bg-blue-50/90 hover:bg-blue-100/90',
        badge: 'border-blue-300 bg-blue-100 text-blue-800',
      },
    };
    return tones[key] || {
      row: 'bg-white hover:bg-base-200/60',
      badge: 'border-base-300 bg-base-100 text-base-content/70',
    };
  }

  function paradasColumnClass(column) {
    const classes = {
      tipo: 'min-w-28',
      data: 'min-w-32',
      turno: 'min-w-28',
      horario: 'min-w-28',
      estacao: 'min-w-28',
      linha: 'min-w-28',
      tempo: 'min-w-28',
      responsavel: 'min-w-44',
      status: 'min-w-32',
      descricao: 'min-w-64',
      modelo: 'min-w-36',
      partnumber: 'min-w-40',
      partname: 'min-w-56',
      bqr: 'min-w-40',
      statusmelhoria: 'min-w-44',
      bp: 'min-w-36',
    };
    return classes[compactKey(column)] || 'min-w-28';
  }

  function updateFiltersPanel() {
    els.filterPanel?.classList.toggle('hidden', !state.filtersOpen);
    els.filterToggle?.setAttribute('aria-expanded', state.filtersOpen ? 'true' : 'false');

    let count = 0;
    if (normalizeText(els.search?.value)) count += 1;
    if (normalizeText(els.dateStart?.value)) count += 1;
    if (normalizeText(els.dateEnd?.value)) count += 1;
    filterSelects.forEach((select) => {
      if (normalizeText(select.value)) count += 1;
    });
    if (els.filterCount) {
      els.filterCount.textContent = String(count);
      els.filterCount.classList.toggle('hidden', count < 1);
    }
  }

  function buildUrl() {
    const url = new URL(urls.data, window.location.origin);
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', String(state.perPage));
    const q = normalizeText(els.search?.value);
    if (q) url.searchParams.set('q', q);
    if (els.dateStart?.value) url.searchParams.set('date_start', els.dateStart.value);
    if (els.dateEnd?.value) url.searchParams.set('date_end', els.dateEnd.value);
    filterSelects.forEach((select) => {
      const key = select.dataset.paradasFilter;
      if (key && select.value) url.searchParams.set(key, select.value);
    });
    return url;
  }

  function renderFilters(filters) {
    filterSelects.forEach((select) => {
      const key = select.dataset.paradasFilter;
      const current = select.value;
      const options = Array.isArray(filters?.[key]) ? filters[key] : [];
      select.innerHTML = '<option value="">Todos</option>' + options.map((option) => (
        `<option value="${safeText(option)}">${safeText(option)}</option>`
      )).join('');
      if (options.includes(current)) select.value = current;
    });
  }

  function renderTable(items) {
    state.items = items;
    if (!els.table) return;
    if (!items.length) {
      els.table.innerHTML = `
        <div class="grid min-h-[28rem] place-items-center px-6 text-center text-sm text-base-content/60">
          Nenhuma parada de linha encontrada.
        </div>
      `;
      return;
    }

    const priorityColumns = [
      'Tipo', 'Data', 'Turno', 'Horário', 'Estacao', 'Linha', 'Tempo', 'Responsável',
      'Status', 'Descricao', 'Modelo', 'Part_Number', 'Part_Name', 'BQR', 'Status_Melhoria', 'BP',
    ];
    els.table.innerHTML = `
      <table class="table table-sm table-pin-rows min-w-[104rem]">
        <thead>
          <tr>
            <th class="sticky left-0 z-30 w-20 min-w-20 bg-base-200">Ação</th>
            ${priorityColumns.map((column) => `<th class="whitespace-nowrap ${paradasColumnClass(column)}">${safeText(columnLabel(column))}</th>`).join('')}
          </tr>
        </thead>
        <tbody>
          ${items.map((item) => {
            const rowId = Number(item._row_id || 0);
            const rowTone = improvementStatusTone(item.Status_Melhoria).row;
            return `
              <tr class="border-b border-base-300/70 transition-colors ${rowTone}">
                <td class="sticky left-0 z-[6] bg-inherit">
                  <button type="button" class="btn btn-xs btn-outline btn-square" data-edit-parada="${rowId}" title="Editar">
                    <span class="material-icons text-sm">edit</span>
                  </button>
                </td>
                ${priorityColumns.map((column) => {
                  const value = emptyText(item[column]);
                  if (column === 'Turno') {
                    return `<td><span class="badge ${turnoClass(value)} whitespace-nowrap">${safeText(value)}</span></td>`;
                  }
                  if (column === 'Status_Melhoria') {
                    const tone = improvementStatusTone(value).badge;
                    return `<td class="${paradasColumnClass(column)}"><span class="inline-flex rounded-md border px-2 py-1 text-[0.7rem] font-bold leading-none ${tone}">${safeText(value)}</span></td>`;
                  }
                  if (column === 'Status') {
                    return `<td><span class="badge ${statusClass(value)} whitespace-nowrap">${safeText(value)}</span></td>`;
                  }
                  const wide = ['Descricao', 'Part_Name', 'Responsável'].includes(column);
                  return `<td class="${paradasColumnClass(column)} ${wide ? 'max-w-[18rem] truncate' : 'whitespace-nowrap'}" title="${safeText(item[column] || '')}">${safeText(value)}</td>`;
                }).join('')}
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    `;
  }

  function updateMeta() {
    if (els.quantity) els.quantity.textContent = fmtNumber(state.summary?.quantity ?? state.total);
    if (els.validated) els.validated.textContent = fmtNumber(state.summary?.validated ?? 0);
    if (els.treatedPercent) {
      const percent = Number(state.summary?.treated_percent ?? 0);
      els.treatedPercent.textContent = `${percent.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`;
    }
    if (els.hours) els.hours.textContent = normalizeText(state.summary?.hours) || '000:00:00';
    if (els.pageMeta) els.pageMeta.textContent = `${fmtNumber(state.total)} registro(s) encontrado(s)`;
    if (els.pageLabel) els.pageLabel.textContent = `Página ${state.page} / ${state.pages}`;
    if (els.prev) els.prev.disabled = state.page <= 1;
    if (els.next) els.next.disabled = state.page >= state.pages;
  }

  async function uploadXlsx() {
    const file = els.uploadFile?.files?.[0];
    if (!file || !urls.upload) return;
    els.uploadSubmit.disabled = true;
    setFeedback(els.uploadFeedback, 'Importando planilha...', 'info');
    try {
      const formData = new FormData();
      formData.append('file', file);
      const result = await requestJson(urls.upload, { method: 'POST', body: formData });
      setFeedback(els.feedback, `${result.message || 'Importação concluída.'} ${fmtNumber(result.inserted)} nova(s), ${fmtNumber(result.skipped)} ignorada(s).`, 'success');
      els.uploadModal?.close();
      if (els.uploadFile) els.uploadFile.value = '';
      if (els.uploadFileName) els.uploadFileName.textContent = 'XLSX ou XLSM';
      state.page = 1;
      await loadData();
    } catch (error) {
      setFeedback(els.uploadFeedback, error.message || 'Falha ao importar planilha.', 'error');
    } finally {
      els.uploadSubmit.disabled = !(els.uploadFile?.files?.length);
    }
  }

  function renderJobParts() {
    if (!els.partResults) return;
    if (!state.parts.items.length) {
      els.partResults.innerHTML = `
        <div class="col-span-full grid min-h-80 place-items-center rounded-lg border border-dashed border-base-300 px-5 text-center text-sm text-base-content/60">
          Nenhum Part Number encontrado nos JOBs para os filtros informados.
        </div>
      `;
    } else {
      els.partResults.innerHTML = state.parts.items.map((item, index) => {
        const versions = Array.isArray(item.job_versions) ? item.job_versions.join(' · ') : '';
        const image = item.image_url ? `
          <img src="${safeText(item.image_url)}" alt="Foto da peça ${safeText(item.part_number)}" class="h-full w-full object-contain" loading="lazy">
        ` : '<span class="material-icons text-5xl text-base-content/25">image_not_supported</span>';
        return `
          <button type="button" class="group overflow-hidden rounded-xl border border-base-300 bg-base-100 text-left transition hover:-translate-y-0.5 hover:border-primary hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primary" data-select-job-part="${index}">
            <span class="relative flex h-40 items-center justify-center overflow-hidden bg-base-200/60">
              ${image}
              <span class="badge badge-primary absolute right-3 top-3">${safeText(item.version)}</span>
            </span>
            <span class="block space-y-2 p-4">
              <span class="block font-mono text-sm font-black text-primary">${safeText(item.part_number)}</span>
              <span class="block min-h-10 font-semibold leading-5">${safeText(item.part_name || item.part_name_eng || 'Sem Part Name')}</span>
              <span class="block truncate text-xs text-base-content/55" title="${safeText(versions)}">${safeText(versions || `JOB ${item.version}`)}</span>
            </span>
          </button>
        `;
      }).join('');
    }
    if (els.partPageMeta) {
      els.partPageMeta.textContent = `${fmtNumber(state.parts.total)} part numbers · Página ${state.parts.page} de ${state.parts.pages}`;
    }
    if (els.partPrev) els.partPrev.disabled = state.parts.page <= 1;
    if (els.partNext) els.partNext.disabled = state.parts.page >= state.parts.pages;
  }

  async function loadJobParts() {
    if (!urls.jobParts || !els.partResults) return;
    const loadId = ++state.parts.loadId;
    els.partResults.innerHTML = '<div class="col-span-full grid min-h-80 place-items-center"><span class="loading loading-spinner loading-md"></span></div>';
    try {
      const url = new URL(urls.jobParts, window.location.origin);
      url.searchParams.set('page', String(state.parts.page));
      url.searchParams.set('per_page', String(state.parts.perPage));
      url.searchParams.set('include_nc', '1');
      if (state.parts.version) url.searchParams.set('version', state.parts.version);
      if (state.parts.query) url.searchParams.set('q', state.parts.query);
      const payload = await requestJson(url.toString());
      if (loadId !== state.parts.loadId) return;
      state.parts.items = Array.isArray(payload.items) ? payload.items : [];
      state.parts.total = Number(payload.total || 0);
      state.parts.page = Number(payload.page || 1);
      state.parts.pages = Number(payload.pages || 1);
      renderJobParts();
    } catch (error) {
      if (loadId !== state.parts.loadId) return;
      els.partResults.innerHTML = `<div class="col-span-full grid min-h-80 place-items-center px-5 text-center text-sm text-error">${safeText(error.message || 'Não foi possível consultar os JOBs.')}</div>`;
    }
  }

  function openPartSelector() {
    if (normalizeText(els.disposition?.value) === 'melhoria' && !selectedVersion()) {
      setFeedback(els.modalFeedback, 'Selecione o modelo antes do Part Number.', 'error');
      els.editVersion?.focus();
      return;
    }
    const currentItem = state.items.find((item) => Number(item._row_id || 0) === Number(state.editingId)) || {};
    state.parts.version = selectedVersion() || versionFromModel(currentItem.Modelo || field('Modelo')?.value || '');
    state.parts.query = '';
    state.parts.page = 1;
    if (els.partVersion) els.partVersion.value = state.parts.version;
    if (els.partSearch) els.partSearch.value = '';
    if (els.partContext) {
      els.partContext.textContent = state.parts.version
        ? `Catálogo ${state.parts.version} selecionado automaticamente`
        : 'Selecione um modelo para filtrar o catálogo';
    }
    els.partModal?.showModal();
    loadJobParts();
  }

  function renderImprovementBqrs() {
    if (!els.bqrResults) return;
    if (!state.bqrs.items.length) {
      els.bqrResults.innerHTML = `<div class="col-span-full grid min-h-72 place-items-center rounded-lg border border-dashed border-base-300 px-5 text-center text-sm text-base-content/60">${state.bqrs.manual ? 'Nenhuma melhoria encontrada nas listas.' : 'Nenhum BQR de melhoria encontrado para este Part Number.'}</div>`;
    } else {
      els.bqrResults.innerHTML = state.bqrs.items.map((item, index) => `
        <button type="button" class="rounded-xl border border-base-300 bg-base-100 p-4 text-left transition hover:-translate-y-0.5 hover:border-primary hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primary" data-select-improvement-bqr="${index}">
          <span class="flex items-start justify-between gap-3">
            <span class="font-mono text-sm font-black text-primary">${safeText(item.bqr)}</span>
            ${item.status_melhoria ? `<span class="badge badge-outline">${safeText(item.status_melhoria)}</span>` : ''}
          </span>
          <span class="mt-3 block">
            <span class="block text-xs font-semibold uppercase tracking-[0.12em] text-base-content/45">${state.bqrs.manual ? 'Part Number · Part Name' : 'Part Name'}</span>
            <span class="mt-1 block font-semibold">${state.bqrs.manual ? `<span class="font-mono">${safeText(item.part_number || '-')}</span> · ` : ''}${safeText(item.part_name || 'Sem Part Name')}</span>
          </span>
          <span class="mt-3 block">
            <span class="block text-xs font-semibold uppercase tracking-[0.12em] text-base-content/45">Descrição do Problema</span>
            <span class="mt-1 line-clamp-3 block text-sm text-base-content/70">${safeText(item.descricao_problema || 'Sem descrição')}</span>
          </span>
        </button>
      `).join('');
    }
    if (els.bqrResultsMeta) {
      const limited = state.bqrs.manual && state.bqrs.limit && state.bqrs.total >= state.bqrs.limit;
      els.bqrResultsMeta.textContent = `${fmtNumber(state.bqrs.total)} BQR${state.bqrs.total === 1 ? '' : 's'}`
        + (limited ? ` (primeiros ${fmtNumber(state.bqrs.limit)}; refine a pesquisa)` : '');
    }
  }

  async function loadImprovementBqrs() {
    const partNumber = normalizeText(field('Part_Number')?.value);
    if (!urls.improvementBqrs || (!partNumber && !state.bqrs.manual) || !els.bqrResults) return;
    const loadId = ++state.bqrs.loadId;
    els.bqrResults.innerHTML = '<div class="col-span-full grid min-h-72 place-items-center"><span class="loading loading-spinner loading-md"></span></div>';
    try {
      const url = new URL(urls.improvementBqrs, window.location.origin);
      if (state.bqrs.manual) url.searchParams.set('scope', 'all');
      else url.searchParams.set('part_number', partNumber);
      if (state.bqrs.query) url.searchParams.set('q', state.bqrs.query);
      const payload = await requestJson(url.toString());
      if (loadId !== state.bqrs.loadId) return;
      state.bqrs.items = Array.isArray(payload.items) ? payload.items : [];
      state.bqrs.total = Number(payload.total || 0);
      state.bqrs.limit = Number(payload.limit || 0);
      renderImprovementBqrs();
    } catch (error) {
      if (loadId !== state.bqrs.loadId) return;
      els.bqrResults.innerHTML = `<div class="col-span-full grid min-h-72 place-items-center px-5 text-center text-sm text-error">${safeText(error.message || 'Não foi possível consultar os BQRs.')}</div>`;
    }
  }

  function openBqrSelector(manual = false) {
    const partNumber = normalizeText(field('Part_Number')?.value);
    if (!partNumber && !manual) {
      notify('warning', 'Selecione um Part Number antes do BQR.');
      return;
    }
    state.bqrs.manual = manual === true;
    state.bqrs.query = '';
    state.bqrs.items = [];
    state.bqrs.total = 0;
    if (els.bqrSearch) {
      els.bqrSearch.value = '';
      els.bqrSearch.placeholder = state.bqrs.manual
        ? 'BQR, Part Number, Part Name, BP ou status...'
        : 'BQR, Part Name ou descrição do problema...';
    }
    if (els.bqrTitle) els.bqrTitle.textContent = state.bqrs.manual ? 'Selecionar Melhoria manualmente' : 'Selecionar BQR';
    if (els.bqrContext) {
      els.bqrContext.textContent = state.bqrs.manual
        ? 'Todas as melhorias das listas mestras (ativa e arquivo), sem filtro de Part Number.'
        : [partNumber, normalizeText(field('Part_Name')?.value)].filter(Boolean).join(' · ');
    }
    els.bqrModal?.showModal();
    loadImprovementBqrs();
  }

  async function loadData() {
    if (!urls.data) return;
    updateFiltersPanel();
    if (els.table) {
      els.table.innerHTML = `
        <div class="grid min-h-[28rem] place-items-center px-6 text-center text-sm text-base-content/60">
          <span class="loading loading-spinner loading-md"></span>
        </div>
      `;
    }
    try {
      const response = await fetch(buildUrl(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar paradas de linha.');
      state.total = Number(payload.total || 0);
      state.grandTotal = Number(payload.grand_total || state.total || 0);
      state.summary = payload.summary || { quantity: state.total, validated: 0, treated_percent: 0, hours: '000:00:00' };
      state.page = Number(payload.page || 1);
      state.pages = Number(payload.pages || 1);
      renderFilters(payload.filters || {});
      renderTable(Array.isArray(payload.items) ? payload.items : []);
      updateMeta();
      setFeedback(els.feedback, '', 'info');
    } catch (error) {
      setFeedback(els.feedback, error.message || 'Falha ao carregar paradas de linha.', 'error');
      renderTable([]);
      updateMeta();
    }
  }

  function clearForm() {
    state.editingId = 0;
    fieldInputs.forEach((input) => {
      input.value = '';
    });
    if (els.disposition) els.disposition.value = '';
    if (els.editVersion) els.editVersion.value = '';
    if (els.responsibleBuilding) els.responsibleBuilding.value = '';
    setPart('', '', false);
    setBqr('', '', '');
    applyDisposition('', true);
    setFeedback(els.modalFeedback, '', 'info');
    if (els.modalEyebrow) els.modalEyebrow.textContent = 'Cadastro';
    if (els.modalTitle) els.modalTitle.textContent = 'Nova parada de linha';
    if (els.modalSubtitle) els.modalSubtitle.textContent = 'Preencha as informações do evento.';
    els.delete?.classList.add('hidden');
    updatePartButtonState();
  }

  function openCreateModal() {
    clearForm();
    setModalMode('create');
    els.modal?.showModal();
  }

  function openEditModal(rowId) {
    const item = state.items.find((entry) => Number(entry._row_id || 0) === Number(rowId));
    if (!item) return;
    clearForm();
    state.editingId = Number(rowId);
    fieldInputs.forEach((input) => {
      const column = input.dataset.paradasField;
      input.value = column === 'Data' ? toDateInput(item[column]) : normalizeText(item[column]);
    });
    setPart(item.Part_Number || '', item.Part_Name || '', false);
    setBqr(item.BQR || '', item.Status_Melhoria || '', item.BP || '');
    if (els.editVersion) els.editVersion.value = versionFromModel(item.Modelo || '');
    const disposition = inferDisposition(item.BQR || '', item.Status_Melhoria || '') || 'melhoria';
    if (els.responsibleBuilding) {
      els.responsibleBuilding.value = disposition === 'outro_responsavel' ? normalizeText(item.BP) : '';
    }
    applyDisposition(disposition, true);
    if (els.modalEyebrow) els.modalEyebrow.textContent = 'Complementar Master';
    if (els.modalTitle) els.modalTitle.textContent = emptyText(item.Descricao);
    if (els.modalSubtitle) {
      els.modalSubtitle.textContent = [
        emptyText(item.Tipo),
        emptyText(item.Linha),
        emptyText(item.Estacao),
        emptyText(item.Data),
      ].filter((value) => value && value !== '-').join(' · ');
    }
    setModalMode('edit');
    updatePartButtonState();
    els.modal?.showModal();
  }

  function collectPayload() {
    const payload = {};
    fieldInputs.forEach((input) => {
      payload[input.dataset.paradasField] = input.value;
    });
    payload.classification = els.disposition?.value || '';
    payload.responsible_building = els.responsibleBuilding?.value || '';
    payload.manual_bqr = normalizeText(payload.classification) === 'melhoria' && state.bqrManual;
    return payload;
  }

  function rowUrl(template, rowId) {
    return template.replace(/\/0(?:$|[?#])/, `/${rowId}`);
  }

  async function saveCurrent() {
    const payload = collectPayload();
    if (payload.classification === 'melhoria' && !payload.manual_bqr && !selectedVersion()) {
      setFeedback(els.modalFeedback, 'Selecione o modelo antes do Part Number.', 'error');
      els.editVersion?.focus();
      return;
    }
    if (payload.classification === 'melhoria' && (!payload.Part_Number || !payload.BQR)) {
      setFeedback(els.modalFeedback, 'Selecione o Part Number e o BQR de melhoria.', 'error');
      return;
    }
    if (payload.classification === 'outro_responsavel' && !payload.responsible_building) {
      setFeedback(els.modalFeedback, 'Selecione o prédio responsável.', 'error');
      return;
    }
    const editing = state.editingId > 0;
    const url = editing ? rowUrl(urls.updateTemplate, state.editingId) : urls.data;
    if (!url) return;
    els.save.disabled = true;
    setFeedback(els.modalFeedback, '', 'info');
    try {
      const response = await fetch(url, {
        method: editing ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || 'Falha ao salvar parada de linha.');
      setFeedback(els.feedback, result.message || 'Registro salvo com sucesso.', 'success');
      els.modal?.close();
      await loadData();
    } catch (error) {
      setFeedback(els.modalFeedback, error.message || 'Falha ao salvar parada de linha.', 'error');
    } finally {
      els.save.disabled = false;
    }
  }

  async function deleteCurrent() {
    if (!state.editingId || !urls.deleteTemplate) return;
    const confirmed = window.confirm(`Excluir a parada #${state.editingId}?`);
    if (!confirmed) return;
    els.delete.disabled = true;
    try {
      const response = await fetch(rowUrl(urls.deleteTemplate, state.editingId), {
        method: 'DELETE',
        headers: { Accept: 'application/json' },
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || 'Falha ao excluir parada de linha.');
      setFeedback(els.feedback, result.message || 'Registro excluído com sucesso.', 'success');
      els.modal?.close();
      await loadData();
    } catch (error) {
      setFeedback(els.modalFeedback, error.message || 'Falha ao excluir parada de linha.', 'error');
    } finally {
      els.delete.disabled = false;
    }
  }

  els.filterToggle?.addEventListener('click', () => {
    state.filtersOpen = !state.filtersOpen;
    updateFiltersPanel();
  });
  els.clearFilters?.addEventListener('click', () => {
    if (els.search) els.search.value = '';
    if (els.dateStart) els.dateStart.value = '';
    if (els.dateEnd) els.dateEnd.value = '';
    filterSelects.forEach((select) => { select.value = ''; });
    state.page = 1;
    loadData();
  });
  els.search?.addEventListener('input', () => {
    clearTimeout(state.searchTimer);
    state.searchTimer = window.setTimeout(() => {
      state.page = 1;
      loadData();
    }, 250);
    updateFiltersPanel();
  });
  [els.dateStart, els.dateEnd].forEach((input) => {
    input?.addEventListener('change', () => {
      state.page = 1;
      loadData();
    });
  });
  filterSelects.forEach((select) => {
    select.addEventListener('change', () => {
      state.page = 1;
      loadData();
    });
  });
  els.perPage?.addEventListener('change', () => {
    state.perPage = Number(els.perPage.value || 25);
    state.page = 1;
    loadData();
  });
  els.prev?.addEventListener('click', () => {
    if (state.page <= 1) return;
    state.page -= 1;
    loadData();
  });
  els.next?.addEventListener('click', () => {
    if (state.page >= state.pages) return;
    state.page += 1;
    loadData();
  });
  els.refresh?.addEventListener('click', loadData);
  els.newBtn?.addEventListener('click', openCreateModal);
  els.uploadOpen?.addEventListener('click', () => {
    setFeedback(els.uploadFeedback, '', 'info');
    if (els.uploadFile) els.uploadFile.value = '';
    if (els.uploadFileName) els.uploadFileName.textContent = 'XLSX ou XLSM';
    if (els.uploadSubmit) els.uploadSubmit.disabled = true;
    els.uploadModal?.showModal();
  });
  els.uploadFile?.addEventListener('change', () => {
    const file = els.uploadFile.files?.[0];
    if (els.uploadFileName) els.uploadFileName.textContent = file?.name || 'XLSX ou XLSM';
    if (els.uploadSubmit) els.uploadSubmit.disabled = !file;
  });
  els.uploadSubmit?.addEventListener('click', uploadXlsx);
  els.disposition?.addEventListener('change', () => applyDisposition(els.disposition.value, false));
  els.editVersion?.addEventListener('change', () => {
    state.parts.version = els.editVersion.value || '';
    setPart('', '', true);
    updatePartButtonState();
    setFeedback(els.modalFeedback, '', 'info');
  });
  els.responsibleBuilding?.addEventListener('change', () => {
    if (els.disposition?.value === 'outro_responsavel') {
      setBqr('Outro Responsável', 'Problema Processo', els.responsibleBuilding.value || '');
    }
  });
  els.partOpen?.addEventListener('click', openPartSelector);
  els.bqrOpen?.addEventListener('click', () => openBqrSelector(false));
  els.bqrManual?.addEventListener('click', () => openBqrSelector(true));
  els.partVersion?.addEventListener('change', () => {
    state.parts.version = els.partVersion.value || '';
    if (els.editVersion) els.editVersion.value = state.parts.version;
    setPart('', '', true);
    updatePartButtonState();
    state.parts.page = 1;
    loadJobParts();
  });
  els.partSearch?.addEventListener('input', () => {
    clearTimeout(state.parts.searchTimer);
    state.parts.searchTimer = window.setTimeout(() => {
      state.parts.query = normalizeText(els.partSearch.value);
      state.parts.page = 1;
      loadJobParts();
    }, 250);
  });
  els.partPrev?.addEventListener('click', () => {
    if (state.parts.page <= 1) return;
    state.parts.page -= 1;
    loadJobParts();
  });
  els.partNext?.addEventListener('click', () => {
    if (state.parts.page >= state.parts.pages) return;
    state.parts.page += 1;
    loadJobParts();
  });
  els.partClear?.addEventListener('click', () => {
    setPart('', '', true);
    els.partModal?.close();
  });
  els.partResults?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-select-job-part]');
    if (!button) return;
    const item = state.parts.items[Number(button.dataset.selectJobPart || 0)];
    if (!item) return;
    setPart(item.part_number || '', item.part_name || item.part_name_eng || '', true);
    els.partModal?.close();
  });
  els.bqrSearch?.addEventListener('input', () => {
    clearTimeout(state.bqrs.searchTimer);
    state.bqrs.searchTimer = window.setTimeout(() => {
      state.bqrs.query = normalizeText(els.bqrSearch.value);
      loadImprovementBqrs();
    }, 250);
  });
  els.bqrClear?.addEventListener('click', () => {
    setBqr('', '', '');
    els.bqrModal?.close();
  });
  els.bqrResults?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-select-improvement-bqr]');
    if (!button) return;
    const item = state.bqrs.items[Number(button.dataset.selectImprovementBqr || 0)];
    if (!item) return;
    setBqr(item.bqr || '', item.status_melhoria || '', item.bp || '', state.bqrs.manual);
    if (!normalizeText(field('Part_Number')?.value) || (!normalizeText(field('Part_Name')?.value) && item.part_name)) {
      setPart(field('Part_Number')?.value || item.part_number || '', field('Part_Name')?.value || item.part_name || '', false);
    }
    els.bqrModal?.close();
  });
  els.save?.addEventListener('click', saveCurrent);
  els.delete?.addEventListener('click', deleteCurrent);
  els.table?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-edit-parada]');
    if (!button) return;
    openEditModal(Number(button.dataset.editParada || 0));
  });

  loadData();
})();
