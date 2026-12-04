(() => {
  const root = document.getElementById('campaign-root');
  if (!root) return;

  const state = { tab: 'menu', campaigns: [], bqris: [], summary: {}, loading: false };
  const byId = (id) => document.getElementById(id);
  const els = {
    refresh: byId('campaign-refresh'), feedback: byId('campaign-feedback'), loading: byId('campaign-loading'), content: byId('campaign-content'),
    createForm: byId('campaign-create-form'), bqri: byId('campaign-bqri'), bqriOpen: byId('campaign-bqri-open'), bqriOpenLabel: byId('campaign-bqri-open-label'),
    bqriModal: byId('campaign-bqri-modal'), bqriModalClose: byId('campaign-bqri-modal-close'), bqriSearch: byId('campaign-bqri-search'),
    bqriCardList: byId('campaign-bqri-card-list'), bqriCardMeta: byId('campaign-bqri-card-meta'),
    time: byId('campaign-time'), people: byId('campaign-people'), description: byId('campaign-description'), createSubmit: byId('campaign-create-submit'),
    bqriEmpty: byId('campaign-bqri-empty'), bqriDetail: byId('campaign-bqri-detail'), detailBqri: byId('campaign-detail-bqri'),
    detailSource: byId('campaign-detail-source'), detailStatus: byId('campaign-detail-status'), detailModel: byId('campaign-detail-model'),
    detailPn: byId('campaign-detail-pn'), detailName: byId('campaign-detail-name'),
    uploadForm: byId('campaign-upload-form'), uploadSelect: byId('campaign-upload-select'), uploadOpen: byId('campaign-upload-open'), uploadOpenLabel: byId('campaign-upload-open-label'),
    uploadModal: byId('campaign-upload-modal'), uploadModalClose: byId('campaign-upload-modal-close'), uploadSearch: byId('campaign-upload-search'),
    uploadCardList: byId('campaign-upload-card-list'), uploadCardMeta: byId('campaign-upload-card-meta'), uploadQuantity: byId('campaign-upload-quantity'),
    uploadSubmit: byId('campaign-upload-submit'), uploadEmpty: byId('campaign-upload-empty'), uploadDetail: byId('campaign-upload-detail'),
    uploadId: byId('campaign-upload-id'), uploadStatus: byId('campaign-upload-status'), uploadBqri: byId('campaign-upload-bqri'),
    uploadCurrent: byId('campaign-upload-current'), uploadTime: byId('campaign-upload-time'), uploadDescription: byId('campaign-upload-description'),
    recordSearch: byId('campaign-record-search'), statusFilter: byId('campaign-status-filter'), recordBody: byId('campaign-record-body'), recordEmpty: byId('campaign-record-empty'),
    statTotal: byId('campaign-stat-total'), statActive: byId('campaign-stat-active'), statVins: byId('campaign-stat-vins'), statTime: byId('campaign-stat-time'),
    editModal: byId('campaign-edit-modal'), editForm: byId('campaign-edit-form'), editId: byId('campaign-edit-id'), editTitle: byId('campaign-edit-title'),
    editContext: byId('campaign-edit-context'), editPeople: byId('campaign-edit-people'), editEnd: byId('campaign-edit-end'),
    editDescription: byId('campaign-edit-description'), editSubmit: byId('campaign-edit-submit'), editClose: byId('campaign-edit-close'), editCancel: byId('campaign-edit-cancel'),
  };

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const normalize = (value) => String(value || '').trim().toLocaleUpperCase('pt-BR');
  const integer = (value) => Number(value || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 });

  function showFeedback(message = '', type = 'info') {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message
      ? `<span class="material-icons">${type === 'error' ? 'error' : type === 'success' ? 'check_circle' : type === 'warning' ? 'warning' : 'info'}</span><span>${escapeHtml(message)}</span>`
      : '';
  }

  function setLoading(active) {
    state.loading = active;
    els.loading.classList.toggle('hidden', !active);
    els.content.classList.toggle('hidden', active);
    els.refresh.disabled = active;
    els.refresh.innerHTML = active
      ? '<span class="loading loading-spinner loading-xs"></span>Atualizando'
      : '<span class="material-icons text-base">refresh</span>Atualizar';
  }

  async function requestJson(url, options = {}) {
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    let data = {};
    try { data = await response.json(); } catch (_error) { data = {}; }
    if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível concluir a operação.');
    return data;
  }

  function selectedBqri() {
    const key = normalize(els.bqri.value);
    return state.bqris.find((item) => normalize(item.bqri) === key) || null;
  }

  function selectedCampaign() {
    const key = normalize(els.uploadSelect.value);
    return state.campaigns.find((item) => normalize(item.id_campanha) === key) || null;
  }

  function renderBqriOptions() {
    const previous = els.bqri.value;
    const query = normalize(els.bqriSearch.value);
    const filtered = state.bqris.filter((item) => !query || normalize([
      item.bqri, item.part_number, item.part_name, item.modelo, item.brand,
    ].join(' ')).includes(query));
    els.bqri.innerHTML = '<option value="">Selecione um BQRI</option>' + filtered.map((item) => (
      `<option value="${escapeHtml(item.bqri)}">${escapeHtml(item.bqri)} · ${escapeHtml(item.part_number || 'Sem PN')} · ${escapeHtml(item.part_name || 'Sem nome')}</option>`
    )).join('');
    if (filtered.some((item) => item.bqri === previous)) els.bqri.value = previous;
    renderBqriDetail();
  }

  function renderBqriDetail() {
    const item = selectedBqri();
    els.bqriEmpty.classList.toggle('hidden', Boolean(item));
    els.bqriDetail.classList.toggle('hidden', !item);
    if (!item) return;
    els.detailBqri.textContent = item.bqri;
    els.detailSource.textContent = item.source || 'Atual';
    els.detailStatus.textContent = item.status || 'Sem status';
    els.detailModel.textContent = item.modelo || 'Não identificado';
    els.detailPn.textContent = item.part_number || '-';
    els.detailName.textContent = item.part_name || '-';
  }

  function renderUploadOptions(preferredId = '') {
    const previous = preferredId || els.uploadSelect.value;
    els.uploadSelect.innerHTML = '<option value="">Selecione uma campanha</option>' + state.campaigns.map((item) => (
      `<option value="${escapeHtml(item.id_campanha)}">${escapeHtml(item.id_campanha)} · ${escapeHtml(item.modelo || 'Sem modelo')} · ${escapeHtml(item.bqri)}</option>`
    )).join('');
    if (state.campaigns.some((item) => item.id_campanha === previous)) els.uploadSelect.value = previous;
    renderUploadDetail();
  }

  function renderUploadDetail() {
    const item = selectedCampaign();
    els.uploadEmpty.classList.toggle('hidden', Boolean(item));
    els.uploadDetail.classList.toggle('hidden', !item);
    els.uploadSubmit.disabled = !item;
    if (!item) return;
    els.uploadId.textContent = item.id_campanha;
    els.uploadBqri.textContent = item.bqri;
    els.uploadStatus.textContent = item.status;
    els.uploadStatus.className = `badge ${item.status === 'Concluída' ? 'badge-success badge-outline' : 'badge-warning badge-outline'}`;
    els.uploadCurrent.textContent = integer(item.qtd_vins);
    els.uploadTime.textContent = item.tempo_total || '000:00:00';
    els.uploadDescription.textContent = item.descricao || '-';
  }

  function renderBqriCards() {
    const query = normalize(els.bqriSearch.value);
    const filtered = state.bqris.filter((item) => !query || normalize([
      item.bqri, item.part_number, item.part_name, item.modelo, item.brand,
    ].join(' ')).includes(query));
    const visible = filtered.slice(0, 80);
    els.bqriCardList.innerHTML = visible.length ? visible.map((item) => `
      <button type="button" class="campaign-choice-card ${normalize(els.bqri.value) === normalize(item.bqri) ? 'is-selected' : ''}" data-select-bqri="${escapeHtml(item.bqri)}">
        <span class="flex min-w-0 flex-1 flex-col gap-2 text-left">
          <span class="flex flex-wrap items-center gap-2">
            <strong class="font-mono text-sm text-primary">${escapeHtml(item.bqri)}</strong>
            <span class="badge badge-ghost badge-sm">${escapeHtml(item.source || 'Atual')}</span>
            ${item.status ? `<span class="badge badge-outline badge-sm">${escapeHtml(item.status)}</span>` : ''}
          </span>
          <span class="grid gap-1 sm:grid-cols-[minmax(8rem,.45fr)_minmax(0,1fr)]">
            <span class="font-mono text-xs font-bold">${escapeHtml(item.part_number || 'Sem PN')}</span>
            <span class="truncate text-sm font-semibold">${escapeHtml(item.part_name || 'Sem nome')}</span>
          </span>
          <span class="text-xs text-base-content/50">${escapeHtml(item.modelo || 'Modelo não identificado')}</span>
        </span>
        <span class="material-icons text-base-content/35">chevron_right</span>
      </button>`).join('') : '<div class="rounded-lg border border-dashed border-base-300 p-8 text-center text-sm text-base-content/55">Nenhum BQRI encontrado.</div>';
    els.bqriCardMeta.textContent = filtered.length > visible.length
      ? `Exibindo ${visible.length} de ${filtered.length}. Refine a busca para localizar o BQRI.`
      : `${filtered.length} BQRI(s) encontrado(s).`;
    const selected = selectedBqri();
    els.bqriOpenLabel.textContent = selected ? `${selected.bqri} · ${selected.part_number || 'Sem PN'}` : 'Selecionar BQRI';
    renderBqriDetail();
  }

  function renderUploadCards() {
    const query = normalize(els.uploadSearch.value);
    const filtered = state.campaigns.filter((item) => !query || normalize([
      item.id_campanha, item.bqri, item.modelo, item.part_number, item.part_name, item.descricao,
    ].join(' ')).includes(query));
    els.uploadCardList.innerHTML = filtered.length ? filtered.map((item) => `
      <button type="button" class="campaign-choice-card ${normalize(els.uploadSelect.value) === normalize(item.id_campanha) ? 'is-selected' : ''}" data-select-campaign="${escapeHtml(item.id_campanha)}">
        <span class="flex min-w-0 flex-1 flex-col gap-2 text-left">
          <span class="flex flex-wrap items-center gap-2">
            <strong class="font-mono text-sm text-primary">${escapeHtml(item.id_campanha)}</strong>
            <span class="badge badge-sm ${item.status === 'Concluída' ? 'badge-success badge-outline' : 'badge-warning badge-outline'}">${escapeHtml(item.status)}</span>
          </span>
          <span class="font-semibold">${escapeHtml(item.modelo || 'Modelo não identificado')} · ${escapeHtml(item.bqri)}</span>
          <span class="line-clamp-2 text-xs text-base-content/55">${escapeHtml(item.descricao || 'Sem descrição')}</span>
          <span class="text-xs font-semibold text-base-content/65">${integer(item.qtd_vins)} VIN(s) · ${escapeHtml(item.tempo_total || '000:00:00')}</span>
        </span>
        <span class="material-icons text-base-content/35">chevron_right</span>
      </button>`).join('') : '<div class="rounded-lg border border-dashed border-base-300 p-8 text-center text-sm text-base-content/55">Nenhuma campanha encontrada.</div>';
    els.uploadCardMeta.textContent = `${filtered.length} campanha(s) encontrada(s).`;
    const selected = selectedCampaign();
    els.uploadOpenLabel.textContent = selected ? `${selected.id_campanha} · ${selected.modelo || 'Sem modelo'}` : 'Selecionar campanha';
    renderUploadDetail();
  }

  function filteredCampaigns() {
    const query = normalize(els.recordSearch.value);
    const status = els.statusFilter.value;
    return state.campaigns.filter((item) => {
      const matchesQuery = !query || normalize([
        item.id_campanha, item.modelo, item.bqri, item.part_number, item.part_name, item.descricao,
      ].join(' ')).includes(query);
      return matchesQuery && (!status || item.status === status);
    });
  }

  function renderStats() {
    const summary = state.summary || {};
    els.statTotal.textContent = integer(summary.campaigns);
    els.statActive.textContent = integer(summary.active);
    els.statVins.textContent = integer(summary.vins);
    els.statTime.textContent = summary.total_time || '000:00:00';
  }

  function renderRecords() {
    const items = filteredCampaigns();
    els.recordBody.innerHTML = items.map((item) => `
      <tr>
        <td><strong class="font-mono text-primary">${escapeHtml(item.id_campanha)}</strong><span class="mt-1 block text-xs text-base-content/45">${escapeHtml(item.bqri)}</span></td>
        <td><span class="badge badge-sm ${item.status === 'Concluída' ? 'badge-success badge-outline' : 'badge-warning badge-outline'}">${escapeHtml(item.status)}</span></td>
        <td><strong>${escapeHtml(item.modelo || 'Não identificado')}</strong><span class="mt-1 block font-mono text-xs text-base-content/45">${escapeHtml(item.part_number || '-')}</span></td>
        <td><span class="text-lg font-black">${integer(item.qtd_vins)}</span></td>
        <td class="campaign-description">${escapeHtml(item.descricao)}</td>
        <td><strong class="font-mono">${escapeHtml(item.tempo_total)}</strong><span class="mt-1 block text-xs text-base-content/45">${escapeHtml(item.tempo_vin)} / VIN</span></td>
        <td>${escapeHtml(item.data_inicio_display)}</td>
        <td>${escapeHtml(item.data_fim_display)}</td>
        <td class="text-right"><button type="button" class="btn btn-ghost btn-sm btn-square" data-edit-campaign="${escapeHtml(item.id_campanha)}" title="Editar campanha"><span class="material-icons text-base">edit</span></button></td>
      </tr>`).join('');
    els.recordEmpty.classList.toggle('hidden', items.length > 0);
  }

  function render(preferredCampaign = '') {
    renderBqriCards();
    renderUploadOptions(preferredCampaign);
    renderUploadCards();
    renderStats();
    renderRecords();
    selectView(state.tab);
  }

  function selectView(tab) {
    state.tab = tab;
    document.querySelectorAll('.campaign-view').forEach((view) => {
      view.classList.toggle('hidden', view.id !== `campaign-view-${tab}`);
    });
  }

  function openDialog(dialog) {
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
  }

  function closeDialog(dialog) {
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
  }

  async function load(preferredCampaign = '') {
    if (state.loading) return;
    setLoading(true);
    try {
      const data = await requestJson(root.dataset.dataUrl);
      state.campaigns = data.campaigns || [];
      state.bqris = data.bqris || [];
      state.summary = data.summary || {};
      render(preferredCampaign);
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      setLoading(false);
    }
  }

  async function createCampaign(event) {
    event.preventDefault();
    const item = selectedBqri();
    if (!item) { showFeedback('Selecione um BQRI válido.', 'warning'); return; }
    const original = els.createSubmit.innerHTML;
    els.createSubmit.disabled = true;
    els.createSubmit.innerHTML = '<span class="loading loading-spinner loading-xs"></span>Cadastrando';
    try {
      const data = await requestJson(root.dataset.campaignUrl, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bqri: item.bqri, tempo_vin: els.time.value, qtd_pessoas: els.people.value, descricao: els.description.value }),
      });
      els.createForm.reset();
      els.bqriSearch.value = '';
      state.tab = 'upload';
      await load(data.id_campanha);
      showFeedback(data.message, 'success');
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      els.createSubmit.disabled = false;
      els.createSubmit.innerHTML = original;
    }
  }

  async function uploadQuantity(event) {
    event.preventDefault();
    const item = selectedCampaign();
    if (!item) { showFeedback('Selecione uma campanha.', 'warning'); return; }
    const original = els.uploadSubmit.innerHTML;
    els.uploadSubmit.disabled = true;
    els.uploadSubmit.innerHTML = '<span class="loading loading-spinner loading-xs"></span>Salvando';
    try {
      const data = await requestJson(`${root.dataset.campaignUrl}/${encodeURIComponent(item.id_campanha)}/quantidade`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ quantidade: els.uploadQuantity.value }),
      });
      els.uploadQuantity.value = '';
      await load(item.id_campanha);
      showFeedback(data.message, 'success');
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      els.uploadSubmit.disabled = false;
      els.uploadSubmit.innerHTML = original;
    }
  }

  function openEdit(campaignId) {
    const item = state.campaigns.find((campaign) => campaign.id_campanha === campaignId);
    if (!item) return;
    els.editId.value = item.id_campanha;
    els.editTitle.textContent = item.id_campanha;
    els.editContext.textContent = `${item.bqri} · ${item.modelo || 'Modelo não identificado'} · ${integer(item.qtd_vins)} VIN(s)`;
    els.editPeople.value = item.qtd_pessoas;
    els.editEnd.value = item.data_fim || '';
    els.editEnd.min = item.data_inicio || '';
    els.editDescription.value = item.descricao || '';
    if (typeof els.editModal.showModal === 'function') els.editModal.showModal();
    else els.editModal.setAttribute('open', '');
  }

  function closeEdit() {
    if (typeof els.editModal.close === 'function') els.editModal.close();
    else els.editModal.removeAttribute('open');
  }

  async function saveEdit(event) {
    event.preventDefault();
    const campaignId = els.editId.value;
    const original = els.editSubmit.innerHTML;
    els.editSubmit.disabled = true;
    els.editSubmit.innerHTML = '<span class="loading loading-spinner loading-xs"></span>Salvando';
    try {
      const data = await requestJson(`${root.dataset.campaignUrl}/${encodeURIComponent(campaignId)}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ qtd_pessoas: els.editPeople.value, data_fim: els.editEnd.value, descricao: els.editDescription.value }),
      });
      closeEdit();
      await load();
      showFeedback(data.message, 'success');
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      els.editSubmit.disabled = false;
      els.editSubmit.innerHTML = original;
    }
  }

  document.addEventListener('click', (event) => {
    const destination = event.target.closest('[data-campaign-destination]');
    if (destination) selectView(destination.dataset.campaignDestination);
    const back = event.target.closest('[data-campaign-back]');
    if (back) selectView('menu');
    const bqri = event.target.closest('[data-select-bqri]');
    if (bqri) {
      els.bqri.value = bqri.dataset.selectBqri;
      renderBqriCards();
      closeDialog(els.bqriModal);
    }
    const campaign = event.target.closest('[data-select-campaign]');
    if (campaign) {
      els.uploadSelect.value = campaign.dataset.selectCampaign;
      renderUploadCards();
      closeDialog(els.uploadModal);
    }
    const edit = event.target.closest('[data-edit-campaign]');
    if (edit) openEdit(edit.dataset.editCampaign);
  });
  els.refresh.addEventListener('click', () => load());
  els.bqriSearch.addEventListener('input', renderBqriCards);
  els.bqriOpen.addEventListener('click', () => {
    renderBqriCards();
    openDialog(els.bqriModal);
    window.setTimeout(() => els.bqriSearch.focus(), 0);
  });
  els.bqriModalClose.addEventListener('click', () => closeDialog(els.bqriModal));
  els.uploadSearch.addEventListener('input', renderUploadCards);
  els.uploadOpen.addEventListener('click', () => {
    renderUploadCards();
    openDialog(els.uploadModal);
    window.setTimeout(() => els.uploadSearch.focus(), 0);
  });
  els.uploadModalClose.addEventListener('click', () => closeDialog(els.uploadModal));
  els.recordSearch.addEventListener('input', renderRecords);
  els.statusFilter.addEventListener('change', renderRecords);
  els.createForm.addEventListener('submit', createCampaign);
  els.uploadForm.addEventListener('submit', uploadQuantity);
  els.editForm.addEventListener('submit', saveEdit);
  els.editClose.addEventListener('click', closeEdit);
  els.editCancel.addEventListener('click', closeEdit);
  load();
})();
