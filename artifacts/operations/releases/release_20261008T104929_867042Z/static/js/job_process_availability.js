(() => {
  function normalizeStatus(status) {
    const value = String(status || 'producao').trim().toLowerCase();
    return ['producao', 'phase_out', 'obsoleto'].includes(value) ? value : 'producao';
  }

  function statusLabel(status) {
    return ({producao: 'Produção', phase_out: 'Phase Out', obsoleto: 'Obsoleto'})[normalizeStatus(status)];
  }

  function createBadge(status) {
    const value = normalizeStatus(status);
    const badge = document.createElement('span');
    badge.className = `badge badge-sm absolute right-2 top-2 z-10 font-semibold ${value === 'producao' ? 'badge-success' : value === 'phase_out' ? 'badge-warning' : 'badge-neutral'}`;
    badge.dataset.jobStatusBadge = value;
    badge.textContent = statusLabel(value);
    return badge;
  }

  function attachBadge(button, status) {
    if (!button) return;
    button.classList.add('relative');
    button.querySelector('[data-job-status-badge]')?.remove();
    button.appendChild(createBadge(status));
  }

  window.QAPPJobStatus = {normalizeStatus, statusLabel, createBadge, attachBadge};

  const selectors = [
    '[data-act-brand]',
    '.brand-btn[data-marca]',
    '#marca-chery', '#marca-changan', '#marca-hyundai',
    '#log-marca-chery', '#log-marca-changan', '#log-marca-hyundai',
  ].join(',');

  function brandKey(element) {
    const raw = element.dataset.actBrand
      || element.dataset.marca
      || element.id.replace(/^log-marca-/, '').replace(/^marca-/, '');
    const value = String(raw || '').trim().toLowerCase();
    if (value.includes('changan')) return 'changan';
    if (value.includes('chery')) return 'chery';
    if (value.includes('hyundai')) return 'hyundai';
    return value;
  }

  async function applyAvailability() {
    const buttons = [...document.querySelectorAll(selectors)];
    if (!buttons.length) return;
    buttons.forEach((button) => {
      if (brandKey(button) !== 'nacional') button.classList.add('invisible', 'pointer-events-none');
    });
    try {
      const response = await fetch('/banco-dados/api/job-process-availability', {headers: {'Accept': 'application/json'}});
      const result = await response.json();
      if (!response.ok || !result.ok) return;
      const brands = result.brands || [];
      const enabled = new Set(
        brands
          .filter((brand) => normalizeStatus(brand.status) !== 'obsoleto' && brand.enabled && (brand.cars || []).some((car) => car.enabled && (car.versions || []).some((version) => version.enabled)))
          .map((brand) => String(brand.key || '').toLowerCase()),
      );
      const byKey = new Map(brands.map((brand) => [String(brand.key || '').toLowerCase(), brand]));
      buttons.forEach((button) => {
        const key = brandKey(button);
        if (key === 'nacional') return;
        const brand = byKey.get(key);
        const isEnabled = Boolean(brand && enabled.has(key));
        button.classList.remove('invisible', 'pointer-events-none');
        button.classList.toggle('hidden', !isEnabled);
        button.setAttribute('aria-hidden', isEnabled ? 'false' : 'true');
        if (isEnabled) attachBadge(button, brand.status);
      });
    } catch (error) {
      buttons.forEach((button) => button.classList.remove('invisible', 'pointer-events-none'));
      console.warn('Não foi possível aplicar a disponibilidade das marcas.', error);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', applyAvailability);
  else applyAvailability();
})();
