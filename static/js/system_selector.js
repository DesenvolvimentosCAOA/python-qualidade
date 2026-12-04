(() => {
  const root = document.querySelector('.central');
  const input = document.getElementById('system-search');
  const status = document.getElementById('system-search-status');
  const empty = document.getElementById('system-search-empty');
  const recentNav = document.getElementById('system-recent');
  const recentList = document.getElementById('system-recent-list');
  const categories = [...document.querySelectorAll('[data-system-category]')];
  const normalize = (value) => String(value || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  const items = [...document.querySelectorAll('[data-system-item]')].map((item) => ({
    item,
    link: item.querySelector('a[href]'),
    text: normalize(item.querySelector('[data-search]')?.dataset.search),
  }));
  const visibleLinks = () => items.filter(({ item }) => !item.hidden).map(({ link }) => link).filter(Boolean);

  // Acessos recentes: conveniência local por usuário; a página funciona sem armazenamento.
  const RECENT_KEY = root?.dataset.recentKey || 'qapp:central-recent';
  const RECENT_MAX = 4;
  const readRecent = () => {
    try {
      const value = JSON.parse(window.localStorage.getItem(RECENT_KEY) || '[]');
      return Array.isArray(value) ? value.filter((key) => typeof key === 'string') : [];
    } catch (_) {
      return [];
    }
  };
  const saveRecent = (key) => {
    try {
      const next = [key, ...readRecent().filter((value) => value !== key)].slice(0, RECENT_MAX);
      window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
    } catch (_) { /* armazenamento indisponível */ }
  };
  const renderRecent = () => {
    if (!recentNav || !recentList) return;
    recentList.replaceChildren();
    readRecent().forEach((key) => {
      // Só mostra módulos que estão na página (respeita as permissões do usuário).
      const source = document.querySelector(`[data-system-key="${CSS.escape(key)}"]`);
      if (!source) return;
      const chip = document.createElement('a');
      chip.href = source.getAttribute('href');
      chip.dataset.systemKey = key;
      const icon = document.createElement('i');
      icon.className = source.querySelector('.system-select-icon > .bi')?.className || 'bi bi-grid';
      icon.setAttribute('aria-hidden', 'true');
      chip.append(icon, document.createTextNode(source.dataset.systemLabel || key));
      recentList.appendChild(chip);
    });
    recentNav.hidden = !recentList.children.length || Boolean(input?.value.trim());
  };
  document.addEventListener('click', (event) => {
    const link = event.target instanceof Element ? event.target.closest('[data-system-key]') : null;
    if (link) saveRecent(link.dataset.systemKey);
  });
  renderRecent();

  if (!input) return;
  const apply = () => {
    const terms = normalize(input.value).split(/\s+/).filter(Boolean);
    let visible = 0;
    items.forEach(({ item, text }) => {
      const match = terms.every((term) => text.includes(term));
      item.hidden = !match;
      if (match) visible += 1;
    });
    categories.forEach((category) => {
      category.hidden = !category.querySelector('[data-system-item]:not([hidden])');
    });
    if (empty) empty.hidden = !terms.length || visible > 0;
    if (status) {
      status.textContent = terms.length
        ? `${visible} de ${items.length} módulos${visible ? ' · Enter abre o primeiro, ↓ navega' : ''}`
        : '';
    }
    if (recentNav) recentNav.hidden = Boolean(terms.length) || !recentList?.children.length;
  };

  input.addEventListener('input', apply);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && input.value) {
      input.value = '';
      apply();
    } else if (event.key === 'Enter') {
      const first = visibleLinks()[0];
      if (first && input.value.trim()) first.click();
    } else if (event.key === 'ArrowDown') {
      const first = visibleLinks()[0];
      if (first) {
        event.preventDefault();
        first.focus();
      }
    }
  });
  // Setas navegam entre os módulos visíveis; ↑ no primeiro volta para a busca.
  document.getElementById('system-modules')?.addEventListener('keydown', (event) => {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    const links = visibleLinks();
    const index = links.indexOf(document.activeElement);
    if (index < 0) return;
    event.preventDefault();
    if (event.key === 'ArrowUp' && index === 0) input.focus();
    else links[Math.max(0, Math.min(links.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)))].focus();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target;
    if (target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
    event.preventDefault();
    input.focus();
  });
})();
