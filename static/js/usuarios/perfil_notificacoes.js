(function () {
  'use strict';

  const card = document.getElementById('perfil-notificacoes');
  if (!card) return;
  const list = document.getElementById('perfil-notificacoes-lista');
  const status = document.getElementById('perfil-notificacoes-status');
  const url = card.getAttribute('data-url') || '';
  if (!list || !url) return;

  function setStatus(text) {
    if (status) status.textContent = text || '';
  }

  function render(items, canSave) {
    list.innerHTML = '';
    if (!items.length) {
      const empty = document.createElement('li');
      empty.className = 'acc-empty';
      empty.textContent = 'Nenhuma notificação disponível para o seu acesso.';
      list.appendChild(empty);
      return;
    }
    items.forEach(function (item) {
      const li = document.createElement('li');
      li.className = 'flex items-center justify-between gap-3 py-2';
      const copy = document.createElement('div');
      const title = document.createElement('strong');
      title.textContent = item.label;
      const detail = document.createElement('span');
      detail.className = 'block text-sm text-base-content/60';
      detail.textContent = item.detail || '';
      copy.appendChild(title);
      copy.appendChild(detail);
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.className = 'toggle toggle-primary toggle-sm';
      input.checked = !!item.ativa;
      input.disabled = !canSave;
      input.setAttribute('aria-label', 'Receber notificação: ' + item.label);
      input.addEventListener('change', function () { save(item.key, input); });
      li.appendChild(copy);
      li.appendChild(input);
      list.appendChild(li);
    });
  }

  async function load() {
    try {
      const response = await fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error((payload && payload.error) || 'Falha ao carregar.');
      render(payload.items || [], payload.can_save !== false);
      if (payload.can_save === false) setStatus('Sua conta não tem matrícula; as preferências não podem ser salvas.');
    } catch (error) {
      setStatus(error.message || 'Não foi possível carregar as notificações.');
    }
  }

  async function save(key, input) {
    const wanted = input.checked;
    input.disabled = true;
    try {
      const response = await fetch(url + '/' + encodeURIComponent(key), {
        method: 'PUT',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
        body: JSON.stringify({ ativa: wanted }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error((payload && payload.error) || 'Falha ao salvar.');
      setStatus(wanted ? 'Notificação ligada.' : 'Notificação desligada.');
    } catch (error) {
      input.checked = !wanted;
      setStatus(error.message || 'Não foi possível salvar.');
    } finally {
      input.disabled = false;
    }
  }

  load();
})();
