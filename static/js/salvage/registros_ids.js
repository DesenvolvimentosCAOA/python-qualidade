(() => {
  const root = document.getElementById('salvage-ids');
  if (!root) return;
  let activeConfirmation = null;

  function toastHost() {
    const container = document.querySelector('#svg-detail-modal[open] .modal-box') || document.body;
    let host = [...container.children].find((item) => item.matches('.toast.toast-end.toast-top'));
    if (!host) {
      host = document.createElement('div');
      host.className = 'toast toast-end toast-top z-[60]';
      host.style.right = '12px';
      container.appendChild(host);
    }
    host.classList.add('svg-toast-host');
    host.classList.toggle('svg-toast-in-modal', container !== document.body);
    host.style.top = container === document.body ? 'calc(var(--nav-height) + 8px)' : '';
    return host;
  }

  function enhanceToast(alert, tone, title, duration = 4000) {
    const message = alert.textContent.trim();
    alert.classList.remove('alert', 'alert-success', 'alert-error', 'alert-warning', 'alert-info');
    alert.classList.add('svg-toast');
    alert.dataset.tone = tone;
    alert.style.setProperty('--svg-toast-duration', `${duration}ms`);
    const icon = document.createElement('span');
    icon.className = `svg-toast-icon bi bi-${({ success: 'check-lg', error: 'x-lg', warning: 'exclamation-lg', info: 'info-lg' })[tone] || 'info-lg'}`;
    icon.setAttribute('aria-hidden', 'true');
    const content = document.createElement('div');
    content.className = 'svg-toast-content';
    const heading = document.createElement('strong');
    heading.textContent = title;
    const detail = document.createElement('span');
    detail.textContent = message;
    content.append(heading, detail);
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'svg-toast-close bi bi-x';
    close.setAttribute('aria-label', 'Fechar aviso');
    close.addEventListener('click', (event) => {
      event.stopPropagation();
      alert.remove();
    });
    alert.replaceChildren(icon, content, close);
    return alert;
  }

  document.querySelectorAll('body > .toast.toast-end.toast-top > .alert').forEach((alert) => {
    const tone = alert.classList.contains('alert-error') ? 'error'
      : alert.classList.contains('alert-warning') ? 'warning' : 'success';
    alert.parentElement.classList.add('svg-toast-host');
    enhanceToast(alert, tone, ({ success: 'Concluído', error: 'Não foi possível concluir', warning: 'Atenção' })[tone]);
  });

  function showSalvageToast(tone, title, message, duration = 4000) {
    const alert = window.showToast?.(tone, message, duration);
    if (!alert) return;
    enhanceToast(alert, tone, title, duration);
    // Com o detalhe aberto (top layer do <dialog>), o toast precisa ficar dentro do modal para ser visto.
    const host = toastHost();
    if (alert.parentElement !== host) host.appendChild(alert);
  }

  function confirmInToast(form) {
    activeConfirmation?.remove();
    const deleting = form.action.endsWith('/excluir');
    const alert = document.createElement('div');
    alert.className = 'alert alert-warning svg-toast-persistent';
    alert.setAttribute('role', 'alertdialog');
    alert.textContent = form.dataset.svgConfirm;
    enhanceToast(alert, deleting ? 'error' : 'warning', deleting ? 'Excluir este ID?' : 'Cancelar este ID?');
    alert.setAttribute('aria-label', deleting ? 'Confirmar exclusão do ID' : 'Confirmar cancelamento do ID');
    const actions = document.createElement('div');
    actions.className = 'flex w-full justify-end gap-2';
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.className = 'btn btn-sm btn-ghost';
    cancel.textContent = 'Voltar';
    cancel.addEventListener('click', () => {
      alert.remove();
      activeConfirmation = null;
      form.querySelector('button[type="submit"]')?.focus();
    });
    const accept = document.createElement('button');
    accept.type = 'button';
    accept.className = deleting ? 'btn btn-sm btn-error' : 'btn btn-sm btn-warning';
    accept.textContent = deleting ? 'Excluir ID' : 'Cancelar ID';
    accept.addEventListener('click', () => {
      accept.disabled = true;
      form.dataset.svgConfirmed = '1';
      form.requestSubmit();
    });
    actions.append(cancel, accept);
    actions.classList.add('svg-toast-actions');
    alert.appendChild(actions);
    toastHost().appendChild(alert);
    activeConfirmation = alert;
    cancel.focus();
  }

  root.addEventListener('submit', (event) => {
    const form = event.target.closest('form[data-svg-confirm]');
    if (!form || form.dataset.svgConfirmed === '1') return;
    event.preventDefault();
    confirmInToast(form);
  });

  function openDetail(dialog) {
    dialog.querySelector('[data-svg-close]')?.addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => {
      const url = new URL(location.href);
      if (url.searchParams.has('view')) {
        url.searchParams.delete('view');
        history.replaceState(null, '', url);
      }
    });
    prepareDetail(dialog);
    dialog.showModal();
  }

  root.addEventListener('click', async (event) => {
    const link = event.target.closest('[data-svg-view]');
    if (!link) return;
    event.preventDefault();
    try {
      const response = await fetch(link.href, { headers: { Accept: 'text/html' } });
      if (!response.ok) throw new Error('Falha ao abrir o ID.');
      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      const detail = page.getElementById('svg-detail-modal');
      if (!detail) throw new Error('Detalhes do ID indisponíveis.');
      root.querySelector('#svg-detail-modal')?.remove();
      root.appendChild(detail);
      history.pushState(null, '', link.href);
      openDetail(detail);
    } catch (error) {
      showSalvageToast('error', 'Falha ao abrir ID', error.message || 'Não foi possível abrir o ID.');
    }
  });

  async function compressPhoto(file) {
    if (!file || file.size < 350 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type.toLowerCase())) return file;
    try {
      const image = await createImageBitmap(file, { imageOrientation: 'from-image' });
      const scale = Math.min(1, 2200 / Math.max(image.width, image.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      const context = canvas.getContext('2d');
      context.fillStyle = '#fff';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      image.close();
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.78));
      if (!blob || blob.size >= file.size * 0.95) return file;
      return new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' });
    } catch (_) {
      return file;
    }
  }

  function syncRepairFields(form) {
    const select = form.querySelector('[data-svg-repair]');
    if (!select) return;
    const repaired = select.value === 'Reparado';
    const type = form.querySelector('[name="tipo_reparo"]');
    const photo = form.querySelector('[name="foto_reparo"]');
    type.required = repaired;
    photo.required = repaired && photo.dataset.hasPhoto !== '1';
    const marks = form.querySelectorAll('[data-svg-required-when-repaired]');
    marks[0].textContent = repaired ? '*' : '';
    marks[1].textContent = photo.required ? '*' : '';
  }

  function syncEfficiency(input) {
    const output = input.form.querySelector('[data-svg-efficiency]');
    const total = Number(input.dataset.total);
    const value = Number(input.value);
    const valid = input.value !== '' && Number.isInteger(value) && value >= 0 && value <= total && total > 0;
    output.textContent = valid ? `${(value * 100 / total).toFixed(1).replace('.', ',')}%` : '—';
  }

  function prepareDetail(dialog) {
    dialog.querySelectorAll('form[data-svg-validation="1"]').forEach(syncRepairFields);
  }

  root.addEventListener('change', (event) => {
    if (event.target.matches('[data-svg-repair]')) syncRepairFields(event.target.form);
  });
  root.addEventListener('input', (event) => {
    if (event.target.matches('[data-svg-recovered]')) syncEfficiency(event.target);
  });
  root.addEventListener('click', (event) => {
    const toggle = event.target.closest('[data-svg-toggle]');
    if (!toggle) return;
    const target = document.getElementById(toggle.dataset.svgToggle);
    target?.classList.toggle('hidden');
    toggle.setAttribute('aria-expanded', target && !target.classList.contains('hidden') ? 'true' : 'false');
    target?.querySelector('select, input')?.focus();
  });
  // Foto ausente no disco: mostra aviso no lugar da imagem quebrada.
  root.addEventListener('error', (event) => {
    if (!event.target.matches?.('img[data-svg-photo]')) return;
    event.target.classList.add('hidden');
    event.target.nextElementSibling?.classList.remove('hidden');
  }, true);

  root.addEventListener('submit', async (event) => {
    const form = event.target.closest('form[data-svg-validation]');
    if (!form) return;
    event.preventDefault();
    if (form.dataset.busy === '1') return;
    const final = form.dataset.svgValidation === '2';
    if (final) {
      const recordId = root.querySelector('#svg-detail-title')?.textContent.trim() || 'este ID';
      const ok = window.confirmDialog
        ? await window.confirmDialog(`Concluir a validação final de ${recordId}? Depois de concluído, o ID não aceita novas validações.`)
        : true;
      if (!ok) return;
    }
    const button = form.querySelector('button[type="submit"]');
    form.dataset.busy = '1';
    button.disabled = true;
    button.classList.add('loading');
    try {
      const data = new FormData(form);
      const file = data.get('foto_reparo');
      if (file instanceof File && file.size) data.set('foto_reparo', await compressPhoto(file));
      const response = await fetch(form.action, { method: 'POST', body: data, headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => null);
      if (!response.ok || !payload?.ok) throw new Error(payload?.error || 'Não foi possível salvar a validação. Tente novamente.');
      try { sessionStorage.setItem('svg-created-toast', payload.message); }
      catch (_) { /* Storage indisponível: a página recarregada mostra o novo estado. */ }
      window.location.assign(payload.redirect);
    } catch (error) {
      showSalvageToast('error', final ? 'Falha na validação final' : 'Falha na validação 1', error.message);
      delete form.dataset.busy;
      button.disabled = false;
      button.classList.remove('loading');
    }
  });

  const existingDetail = root.querySelector('#svg-detail-modal');
  if (existingDetail) openDetail(existingDetail);
  try {
    const message = sessionStorage.getItem('svg-created-toast');
    if (message) {
      sessionStorage.removeItem('svg-created-toast');
      showSalvageToast('success', 'Concluído', message, 5000);
    }
  } catch (_) { /* Storage can be unavailable in private browsing. */ }

  if (root.dataset.mode !== 'registrar') return;

  const steps = ['marca', 'carro', 'versao', 'peca', 'form'];
  const state = { step: 'marca', versions: [], brand: null, car: null, version: null, part: null };
  const feedback = document.getElementById('svg-feedback');
  const back = document.getElementById('svg-back');
  const summary = document.getElementById('svg-selection');
  const search = document.getElementById('svg-part-search');
  let searchTimer;
  let requestSerial = 0;

  function showError(message) {
    feedback.textContent = message;
    feedback.classList.remove('hidden');
  }

  function clearError() {
    feedback.textContent = '';
    feedback.classList.add('hidden');
  }

  function showStep(step) {
    state.step = step;
    document.querySelectorAll('#salvage-ids [data-step]').forEach((section) => {
      section.classList.toggle('hidden', section.dataset.step !== step);
    });
    document.querySelectorAll('#salvage-ids [data-step-label]').forEach((label) => {
      label.classList.toggle('step-primary', steps.indexOf(label.dataset.stepLabel) <= steps.indexOf(step));
    });
    back.classList.toggle('hidden', step === 'marca');
    summary.textContent = [state.brand?.marca_label, state.car?.carro, state.version?.versao, state.part?.part_number]
      .filter(Boolean).join(' / ') || 'Selecione a marca.';
    clearError();
  }

  function optionButton(title, subtitle, onClick, imageUrl = '') {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'flex min-h-20 w-full items-center gap-4 rounded-lg border border-base-300 bg-base-100 px-4 py-3 text-left transition hover:border-primary hover:bg-base-200';
    if (imageUrl) {
      const image = document.createElement('img');
      image.src = imageUrl;
      image.alt = '';
      image.className = 'h-14 w-20 shrink-0 object-contain';
      image.onerror = () => image.remove();
      button.appendChild(image);
    }
    const content = document.createElement('span');
    content.className = 'min-w-0';
    const strong = document.createElement('strong');
    strong.className = 'block break-words';
    strong.textContent = title;
    content.appendChild(strong);
    if (subtitle) {
      const small = document.createElement('small');
      small.className = 'block break-words text-base-content/60';
      small.textContent = subtitle;
      content.appendChild(small);
    }
    button.appendChild(content);
    button.addEventListener('click', onClick);
    return button;
  }

  function renderBrands() {
    const container = document.getElementById('svg-brand-list');
    container.replaceChildren();
    const brands = new Map();
    state.versions.forEach((version) => brands.set(version.marca, version));
    brands.forEach((brand) => {
      container.appendChild(optionButton(brand.marca_label, 'Selecionar marca', () => {
        state.brand = brand;
        state.car = state.version = state.part = null;
        renderCars();
        showStep('carro');
      }, `/static/img/brands/${encodeURIComponent(brand.marca)}.png`));
    });
    if (!brands.size) showError('Nenhuma marca ativa está disponível no JOB.');
  }

  function renderCars() {
    const container = document.getElementById('svg-car-list');
    container.replaceChildren();
    const cars = new Map();
    state.versions.filter((version) => version.marca === state.brand.marca)
      .forEach((version) => cars.set(version.carro, version));
    cars.forEach((car) => container.appendChild(optionButton(car.carro, 'Selecionar carro', () => {
      state.car = car;
      state.version = state.part = null;
      renderVersions();
      showStep('versao');
    })));
  }

  function renderVersions() {
    const container = document.getElementById('svg-version-list');
    container.replaceChildren();
    state.versions.filter((version) => version.marca === state.brand.marca && version.carro === state.car.carro)
      .forEach((version) => container.appendChild(optionButton(version.versao, version.status_label, () => {
        state.version = version;
        state.part = null;
        search.value = '';
        showStep('peca');
        loadParts();
      })));
  }

  async function loadParts() {
    const currentRequest = ++requestSerial;
    const container = document.getElementById('svg-part-list');
    container.textContent = 'Carregando peças...';
    const url = new URL(root.dataset.partsUrl, location.origin);
    url.searchParams.set('table', state.version.table_name);
    url.searchParams.set('q', search.value.trim());
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Não foi possível carregar as peças.');
      if (currentRequest !== requestSerial) return;
      container.replaceChildren();
      (payload.items || []).forEach((part) => container.appendChild(optionButton(part.part_number, part.part_name, () => {
        state.part = part;
        document.getElementById('svg-table-name').value = state.version.table_name;
        document.getElementById('svg-part-number').value = part.part_number;
        const partSummary = document.getElementById('svg-part-summary');
        partSummary.textContent = `${part.part_number} · ${part.part_name || 'Sem descrição'}`;
        showStep('form');
      })));
      if (!payload.items?.length) container.textContent = 'Nenhuma peça encontrada nesta versão.';
    } catch (error) {
      if (currentRequest === requestSerial) {
        container.replaceChildren();
        showError(error.message);
      }
    }
  }

  back.addEventListener('click', () => showStep(steps[steps.indexOf(state.step) - 1]));
  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadParts, 250);
  });
  const form = root.querySelector('form[data-svg-create]');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    button.classList.add('loading');
    clearError();
    try {
      const data = new FormData(form);
      for (const field of ['foto_etiqueta', 'foto_peca']) {
        const file = data.get(field);
        if (file instanceof File && file.size) data.set(field, await compressPhoto(file));
      }
      const response = await fetch(form.action, {
        method: 'POST', body: data, headers: { Accept: 'application/json' },
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok || !payload?.ok) throw new Error(payload?.error || 'Não foi possível registrar o ID. Tente novamente.');
      const message = `${payload.id} registrado com sucesso.`;
      try { sessionStorage.setItem('svg-created-toast', message); }
      catch (_) { showSalvageToast('success', 'ID criado', message); }
      window.location.assign(payload.redirect);
    } catch (error) {
      showSalvageToast('error', 'Falha no cadastro', error.message || 'Falha ao enviar as fotos.');
      button.disabled = false;
      button.classList.remove('loading');
    }
  });

  fetch(root.dataset.catalogUrl, { headers: { Accept: 'application/json' } })
    .then((response) => response.json().then((payload) => ({ response, payload })))
    .then(({ response, payload }) => {
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Catálogo indisponível.');
      state.versions = payload.versions || [];
      renderBrands();
    })
    .catch((error) => showError(error.message));
})();
