(() => {
  const root = document.getElementById('fqe-cbu-addressing');
  if (!root) return;

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const formatNumber = (value) => Number(value || 0).toLocaleString('pt-BR');
  const normalizeAddress = (value) => String(value ?? '').trim().replace(/\s+/g, ' ').toUpperCase();
  const emptyAddressToken = '__SEM_ENDERECO__';

  const feedback = document.getElementById('cbu-address-feedback');
  const screens = [...document.querySelectorAll('[data-address-screen]')];
  const confirmModal = document.getElementById('cbu-address-confirm-modal');
  const confirmTitle = document.getElementById('cbu-address-confirm-title');
  const confirmSummary = document.getElementById('cbu-address-confirm-summary');
  const confirmButton = document.getElementById('cbu-address-confirm');
  let activeWorkflow = null;
  let pendingOperation = null;

  const fetchJson = async (url, options = {}) => {
    const response = await fetch(url, {
      credentials: 'same-origin',
      ...options,
      headers: { Accept: 'application/json', ...(options.headers || {}) },
    });
    const payload = await response.json().catch(() => ({ ok: false, error: 'Resposta inválida do servidor.' }));
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Erro HTTP ${response.status}`);
    return payload;
  };

  const setFeedback = (message = '', type = 'info') => {
    feedback.className = message ? `alert alert-${type}` : 'alert hidden';
    feedback.innerHTML = message
      ? `<i class="bi ${type === 'error' ? 'bi-exclamation-triangle' : type === 'success' ? 'bi-check-circle' : 'bi-info-circle'}"></i><span>${escapeHtml(message)}</span>`
      : '';
  };

  const setBusy = (button, busy, label = 'Processando') => {
    if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
    button.disabled = busy;
    button.innerHTML = busy
      ? `<span class="loading loading-spinner loading-xs"></span>${escapeHtml(label)}`
      : button.dataset.originalHtml;
  };

  const locationsFor = (item) => {
    const locations = Array.isArray(item?.enderecos) ? item.enderecos : [];
    if (locations.length) return locations;
    return Number(item?.qtd || 0) > 0
      ? [{ endereco: normalizeAddress(item?.endereco), quantidade: Number(item?.qtd || 0) }]
      : [];
  };

  const addressName = (value) => normalizeAddress(value) || 'SEM ENDEREÇO';

  const renderLocationBadges = (locations, compact = false) => {
    if (!locations.length) return '<span class="text-base-content/45">Sem saldo endereçado</span>';
    const visible = compact ? locations.slice(0, 2) : locations;
    const badges = visible.map((location) => (
      `<span class="badge badge-outline gap-2 whitespace-nowrap"><i class="bi bi-geo-alt"></i>${escapeHtml(addressName(location.endereco))}<strong>${formatNumber(location.quantidade)}</strong></span>`
    )).join('');
    const remainder = compact && locations.length > visible.length
      ? `<span class="badge badge-ghost">+${locations.length - visible.length}</span>`
      : '';
    return badges + remainder;
  };

  const createWorkflow = (screen) => {
    const mode = screen.dataset.addressWorkflow;
    const role = (name) => screen.querySelector(`[data-role="${name}"]`);
    const workflow = {
      mode,
      screen,
      state: { page: 1, pages: 1, items: [], selected: null, timer: null, loading: false },
      els: {
        search: role('search'), refresh: role('refresh'), body: role('body'), loading: role('loading'),
        meta: role('meta'), page: role('page'), prev: role('prev'), next: role('next'),
        empty: role('empty'), form: role('form'), selectedId: role('selected-id'),
        selectedQty: role('selected-qty'), selectedPn: role('selected-pn'), selectedName: role('selected-name'),
        selectedModel: role('selected-model'), locations: role('locations'), source: role('source'),
        sourceHelp: role('source-help'), quantity: role('quantity'), destination: role('destination'),
        notes: role('notes'), cancel: role('cancel'), submit: role('submit'),
        stepSelect: role('step-select'), stepDetails: role('step-details'), stepConfirm: role('step-confirm'),
      },
    };

    const setStep = (step) => {
      workflow.els.stepSelect.classList.add('step-primary');
      workflow.els.stepDetails.classList.toggle('step-primary', step === 'details' || step === 'confirm');
      workflow.els.stepConfirm.classList.toggle('step-primary', step === 'confirm');
    };

    const buildStockUrl = () => {
      const url = new URL(root.dataset.stockUrl, window.location.origin);
      url.searchParams.set('only_available', '1');
      url.searchParams.set('page', workflow.state.page);
      url.searchParams.set('per_page', '20');
      if (workflow.els.search.value.trim()) url.searchParams.set('q', workflow.els.search.value.trim());
      return url;
    };

    const renderRows = () => {
      if (!workflow.state.items.length) {
        workflow.els.body.innerHTML = '<tr><td colspan="6"><div class="grid min-h-72 place-items-center text-center text-base-content/55"><div><i class="bi bi-inbox text-4xl"></i><p class="mt-2 font-semibold">Nenhum saldo disponível.</p></div></div></td></tr>';
        return;
      }
      workflow.els.body.innerHTML = workflow.state.items.map((item) => {
        const selected = workflow.state.selected?.id_cbu === item.id_cbu;
        return `<tr class="cursor-pointer ${selected ? 'bg-primary/10' : ''}" data-address-row="${escapeHtml(item.id_cbu)}">
          <td><input type="radio" name="cbu-${mode}-item" class="radio radio-primary radio-sm" value="${escapeHtml(item.id_cbu)}" ${selected ? 'checked' : ''} aria-label="Selecionar ${escapeHtml(item.id_cbu)}"></td>
          <td><span class="badge badge-primary badge-outline font-mono font-bold">${escapeHtml(item.id_cbu)}</span></td>
          <td class="font-mono font-semibold">${escapeHtml(item.part_number || '-')}</td>
          <td><div class="max-w-72 truncate" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '-')}</div><div class="mt-1 text-xs text-base-content/50">${escapeHtml(item.carro || '-')} · ${escapeHtml(item.modelo || '-')}</div></td>
          <td class="text-center"><span class="badge badge-success font-bold">${formatNumber(item.qtd)}</span></td>
          <td><div class="flex max-w-md flex-wrap gap-1">${renderLocationBadges(locationsFor(item), true)}</div></td>
        </tr>`;
      }).join('');
    };

    const syncSourceLimit = () => {
      if (mode !== 'move' || !workflow.state.selected) return;
      const sourceToken = workflow.els.source.value;
      const sourceAddress = sourceToken === emptyAddressToken ? '' : sourceToken;
      const location = locationsFor(workflow.state.selected)
        .find((item) => normalizeAddress(item.endereco) === normalizeAddress(sourceAddress));
      const available = Number(location?.quantidade || 0);
      workflow.els.quantity.max = String(available);
      workflow.els.quantity.value = available > 0
        ? String(Math.min(Number(workflow.els.quantity.value || available), available))
        : '';
      workflow.els.sourceHelp.textContent = `Saldo disponível na origem: ${formatNumber(available)} peça(s).`;
    };

    const renderSelected = () => {
      const item = workflow.state.selected;
      workflow.els.empty.classList.toggle('hidden', Boolean(item));
      workflow.els.form.classList.toggle('hidden', !item);
      setStep(item ? 'details' : 'select');
      if (!item) return;

      const locations = locationsFor(item);
      workflow.els.selectedId.textContent = item.id_cbu;
      workflow.els.selectedQty.textContent = `${formatNumber(item.qtd)} peça(s)`;
      workflow.els.selectedPn.textContent = item.part_number || '-';
      workflow.els.selectedName.textContent = item.part_name || '-';
      workflow.els.selectedModel.textContent = `${item.carro || '-'} · ${item.modelo || '-'}`;
      workflow.els.locations.innerHTML = renderLocationBadges(locations);
      if (mode === 'move') {
        workflow.els.source.innerHTML = locations.map((location) => {
          const address = normalizeAddress(location.endereco);
          const token = address || emptyAddressToken;
          return `<option value="${escapeHtml(token)}">${escapeHtml(addressName(address))} · ${formatNumber(location.quantidade)} peça(s)</option>`;
        }).join('');
        workflow.els.quantity.value = locations.length ? String(locations[0].quantidade || '') : '';
        syncSourceLimit();
      }
    };

    const selectItem = (idCbu) => {
      workflow.state.selected = workflow.state.items.find((item) => item.id_cbu === idCbu) || null;
      workflow.els.destination.value = '';
      workflow.els.notes.value = '';
      renderRows();
      renderSelected();
    };

    const loadStock = async () => {
      if (workflow.state.loading) return;
      workflow.state.loading = true;
      workflow.els.loading.classList.remove('hidden');
      workflow.els.loading.classList.add('grid');
      try {
        const payload = await fetchJson(buildStockUrl());
        workflow.state.items = payload.items || [];
        workflow.state.page = Number(payload.page || 1);
        workflow.state.pages = Number(payload.pages || 1);
        if (workflow.state.selected) {
          workflow.state.selected = workflow.state.items.find((item) => item.id_cbu === workflow.state.selected.id_cbu) || null;
        }
        workflow.els.meta.textContent = `${formatNumber(payload.total)} ID(s) disponível(is)`;
        workflow.els.page.textContent = `${workflow.state.page} / ${workflow.state.pages}`;
        workflow.els.prev.disabled = workflow.state.page <= 1;
        workflow.els.next.disabled = workflow.state.page >= workflow.state.pages;
        renderRows();
        renderSelected();
      } catch (error) {
        workflow.state.items = [];
        renderRows();
        setFeedback(error.message, 'error');
      } finally {
        workflow.state.loading = false;
        workflow.els.loading.classList.add('hidden');
        workflow.els.loading.classList.remove('grid');
      }
    };

    const buildPending = () => {
      const item = workflow.state.selected;
      if (!item) throw new Error('Selecione um ID CBU.');
      const destination = normalizeAddress(workflow.els.destination.value);
      if (!destination) throw new Error('Informe o endereço de destino.');

      if (mode === 'move') {
        const sourceToken = workflow.els.source.value;
        const source = sourceToken === emptyAddressToken ? '' : normalizeAddress(sourceToken);
        const quantity = Number(workflow.els.quantity.value || 0);
        const available = Number(workflow.els.quantity.max || 0);
        if (!Number.isInteger(quantity) || quantity <= 0 || quantity > available) {
          throw new Error(`Informe uma quantidade entre 1 e ${formatNumber(available)}.`);
        }
        if (source === destination) throw new Error('O endereço de destino deve ser diferente da origem.');
        return {
          workflow,
          url: root.dataset.moveUrl,
          title: 'Confirmar movimentação',
          payload: { id_cbu: item.id_cbu, endereco_origem: source, endereco_destino: destination, quantidade: quantity, observacao: workflow.els.notes.value.trim() },
          summary: `<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2"><dt class="text-base-content/55">ID</dt><dd class="font-mono font-bold">${escapeHtml(item.id_cbu)}</dd><dt class="text-base-content/55">Quantidade</dt><dd class="font-bold">${formatNumber(quantity)} peça(s)</dd><dt class="text-base-content/55">Origem</dt><dd>${escapeHtml(addressName(source))}</dd><dt class="text-base-content/55">Destino</dt><dd class="font-bold text-primary">${escapeHtml(destination)}</dd></dl>`,
        };
      }

      const currentAddresses = locationsFor(item).map((location) => addressName(location.endereco)).join(' · ');
      return {
        workflow,
        url: root.dataset.readdressUrl,
        title: 'Confirmar reendereçamento',
        payload: { id_cbu: item.id_cbu, endereco_destino: destination, observacao: workflow.els.notes.value.trim() },
        summary: `<div class="alert alert-warning mb-4 text-sm"><i class="bi bi-exclamation-triangle"></i><span>As ${formatNumber(item.qtd)} peça(s) serão movidas integralmente.</span></div><dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2"><dt class="text-base-content/55">ID</dt><dd class="font-mono font-bold">${escapeHtml(item.id_cbu)}</dd><dt class="text-base-content/55">Endereço atual</dt><dd>${escapeHtml(currentAddresses || 'SEM ENDEREÇO')}</dd><dt class="text-base-content/55">Novo endereço</dt><dd class="font-bold text-primary">${escapeHtml(destination)}</dd></dl>`,
      };
    };

    workflow.els.body.addEventListener('click', (event) => {
      const row = event.target.closest('[data-address-row]');
      if (row) selectItem(row.dataset.addressRow);
    });
    workflow.els.refresh.addEventListener('click', () => { workflow.state.page = 1; loadStock(); });
    workflow.els.search.addEventListener('input', () => {
      clearTimeout(workflow.state.timer);
      workflow.state.timer = setTimeout(() => { workflow.state.page = 1; loadStock(); }, 300);
    });
    workflow.els.prev.addEventListener('click', () => { if (workflow.state.page > 1) { workflow.state.page -= 1; loadStock(); } });
    workflow.els.next.addEventListener('click', () => { if (workflow.state.page < workflow.state.pages) { workflow.state.page += 1; loadStock(); } });
    workflow.els.cancel.addEventListener('click', () => selectItem(''));
    workflow.els.destination.addEventListener('input', () => { workflow.els.destination.value = normalizeAddress(workflow.els.destination.value); });
    if (workflow.els.source) workflow.els.source.addEventListener('change', syncSourceLimit);
    workflow.els.form.addEventListener('submit', (event) => {
      event.preventDefault();
      try {
        pendingOperation = buildPending();
        confirmTitle.textContent = pendingOperation.title;
        confirmSummary.innerHTML = pendingOperation.summary;
        setStep('confirm');
        confirmModal.showModal();
      } catch (error) {
        setFeedback(error.message, 'error');
      }
    });

    workflow.load = loadStock;
    workflow.reset = () => selectItem('');
    workflow.setStep = setStep;
    return workflow;
  };

  const workflows = new Map(
    [...document.querySelectorAll('[data-address-workflow]')]
      .map((screen) => [screen.dataset.addressWorkflow, createWorkflow(screen)]),
  );

  const showScreen = (name) => {
    screens.forEach((screen) => screen.classList.toggle('hidden', screen.dataset.addressScreen !== name));
    activeWorkflow = workflows.get(name) || null;
    setFeedback();
    if (activeWorkflow) {
      activeWorkflow.reset();
      activeWorkflow.load();
    }
  };

  document.querySelectorAll('[data-address-action]').forEach((button) => {
    button.addEventListener('click', () => showScreen(button.dataset.addressAction));
  });
  document.querySelectorAll('[data-address-back]').forEach((button) => {
    button.addEventListener('click', () => showScreen(button.dataset.addressBack));
  });

  confirmButton.addEventListener('click', async () => {
    if (!pendingOperation) return;
    setBusy(confirmButton, true, 'Salvando');
    try {
      const payload = await fetchJson(pendingOperation.url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(pendingOperation.payload),
      });
      const workflow = pendingOperation.workflow;
      confirmModal.close();
      pendingOperation = null;
      workflow.reset();
      setFeedback(payload.message, 'success');
      await workflow.load();
    } catch (error) {
      confirmModal.close();
      if (pendingOperation?.workflow) pendingOperation.workflow.setStep('details');
      setFeedback(error.message, 'error');
    } finally {
      setBusy(confirmButton, false);
    }
  });

  confirmModal.addEventListener('close', () => {
    if (pendingOperation?.workflow) pendingOperation.workflow.setStep('details');
  });

  showScreen('home');
})();
