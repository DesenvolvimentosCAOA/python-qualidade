document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('password-reset-requests-root');
  if (!root) return;
  const el = id => document.getElementById(`prr-${id}`);
  const labels = { PENDENTE: 'Pendente', LINK_GERADO: 'Link gerado', RESETADO_PADRAO: 'Senha temporária', CONCLUIDO: 'Concluída', NEGADO: 'Negada' };
  const colors = { PENDENTE: 'badge-warning', LINK_GERADO: 'badge-info', RESETADO_PADRAO: 'badge-success', CONCLUIDO: 'badge-success', NEGADO: 'badge-error' };
  let scope = 'open', page = 1, pages = 1, items = [], selected = null, version = 0, controller, busy = false, timer;
  let canManage = root.dataset.canManage === 'true';
  const notes = new Map();
  const esc = window.QAPP.esc;
  const date = value => {
    if (!value) return '-';
    const normalized = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(value) ? `${value.replace(' ', 'T')}-03:00` : value;
    const parsed = new Date(normalized);
    return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo' });
  };
  const expired = item => item.status === 'LINK_GERADO' && item.reset_expires_at && new Date(item.reset_expires_at).getTime() <= Date.now();
  const badge = item => `<span class="badge ${expired(item) ? 'badge-warning' : colors[item.status] || 'badge-ghost'}">${esc(expired(item) ? 'Link expirado' : labels[item.status] || item.status)}</span>`;
  function status(message) { el('status').textContent = message; }
  function notify(kind, message) { status(message); window.showToast?.(kind, message); }
  async function json(url, options = {}) {
    const response = await fetch(url, { credentials: 'same-origin', cache: 'no-store', ...options });
    if (response.redirected || !response.headers.get('content-type')?.includes('application/json')) throw new Error('Sua sessão pode ter expirado. Entre novamente para continuar.');
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'Não foi possível concluir a solicitação.');
    return payload;
  }
  async function copy(value) {
    try { await navigator.clipboard.writeText(value); return true; } catch (_) {
      const field = document.createElement('textarea'); field.value = value;
      field.style.position = 'fixed'; field.style.left = '-9999px'; document.body.appendChild(field);
      const previous = document.activeElement;
      field.select(); let result = false;
      try { result = document.execCommand('copy'); } catch (_) { result = false; }
      finally { field.remove(); previous?.focus(); }
      return result;
    }
  }
  function filterOptions() {
    const values = scope === 'open' ? ['PENDENTE','LINK_GERADO'] : ['RESETADO_PADRAO','CONCLUIDO','NEGADO'];
    el('filter').innerHTML = '<option value="">Todos os status</option>' + values.map(value => `<option value="${value}">${labels[value]}</option>`).join('');
  }
  function renderDetail() {
    const item = items.find(row => row.id === selected);
    if (!item) { el('detail').innerHTML = '<div class="prr-empty"><i class="bi bi-inbox"></i><h2>Selecione uma solicitação</h2></div>'; return; }
    const url = item.reset_token ? `${location.origin}/reset/${encodeURIComponent(item.reset_token)}` : '';
    el('detail').innerHTML = `<header><div><p class="prr-muted">${esc(item.protocol_code)}</p><h2>${esc(item.requester_name || item.requester_username)}</h2></div>${badge(item)}</header>
      <dl><div><dt>Matrícula</dt><dd>${esc(item.requester_username)}</dd></div><div><dt>Setor</dt><dd>${esc(item.requester_setor || '-')}</dd></div><div><dt>Cargo</dt><dd>${esc(item.requester_cargo || '-')}</dd></div><div><dt>Solicitado em</dt><dd>${esc(date(item.requested_at))}</dd></div></dl>
      <section><h2>Motivo da solicitação</h2><p>${esc(item.request_reason || 'Não informado.')}</p></section>
      ${item.decided_by_username ? `<section><h2>Atendimento</h2><p>${esc(item.decided_by_username)} • ${esc(date(item.decided_at))}</p><p>${esc(item.decision_notes || 'Sem observação.')}</p></section>` : ''}
      ${url && item.status === 'LINK_GERADO' ? `<section><h2>${expired(item) ? 'Link expirado' : 'Link de redefinição'}</h2><p>Validade: ${esc(date(item.reset_expires_at))}</p>${expired(item) ? '<p>O usuário precisa solicitar um novo link.</p>' : `<input class="input input-bordered input-sm" aria-label="Link de redefinição" readonly value="${esc(url)}"><button class="btn btn-outline btn-sm" type="button" data-copy="${esc(url)}"><i class="bi bi-copy"></i> Copiar link</button>`}</section>` : ''}
      ${item.status === 'PENDENTE' && canManage ? `<section><h2>Atender solicitação</h2><label for="prr-notes" class="prr-muted">Observação da decisão (opcional)</label><textarea id="prr-notes" class="textarea textarea-bordered" maxlength="2000">${esc(notes.get(item.id) || '')}</textarea><div class="prr-actions"><button class="btn btn-primary btn-sm" type="button" data-action="generate_link"><i class="bi bi-link-45deg"></i> Gerar link</button><button class="btn btn-outline btn-sm" type="button" data-action="reset_default"><i class="bi bi-key"></i> Senha temporária</button><button class="btn btn-outline btn-error btn-sm" type="button" data-action="deny"><i class="bi bi-x-circle"></i> Negar</button></div></section>` : item.status === 'PENDENTE' ? '<section><p>Acesso somente para consulta.</p></section>' : ''}`;
  }
  function render() {
    el('grid').innerHTML = items.length ? items.map(item => `<tr aria-selected="${selected === item.id}"><td><strong>${esc(item.requester_name || item.requester_username)}</strong><small>${esc(item.requester_username)} • ${esc(item.requester_setor || '-')}</small></td><td><strong>${esc(item.protocol_code)}</strong><small>${esc(date(item.requested_at))}</small></td><td>${badge(item)}</td><td><button type="button" class="btn btn-ghost btn-sm btn-square" data-select="${item.id}" aria-label="Ver solicitação ${esc(item.protocol_code)}" title="Ver solicitação"><i class="bi bi-chevron-right"></i></button></td></tr>`).join('') : '<tr><td colspan="4"><div class="prr-empty"><i class="bi bi-inbox"></i><h2>Nenhuma solicitação encontrada</h2></div></td></tr>';
    renderDetail(); el('prev').disabled = page <= 1 || busy; el('next').disabled = page >= pages || busy;
  }
  async function load() {
    const requestVersion = ++version; controller?.abort(); controller = new AbortController();
    status('Atualizando solicitações...'); root.setAttribute('aria-busy','true');
    items = []; selected = null; render();
    el('prev').disabled = true; el('next').disabled = true;
    const url = new URL(root.dataset.listUrl, location.origin);
    Object.entries({scope, page, per_page:el('size').value, q:el('search').value.trim(), status:el('filter').value}).forEach(([key,value]) => url.searchParams.set(key,value));
    try {
      const data = await json(url, {signal:controller.signal}); if (requestVersion !== version) return;
      items = data.items || []; page = data.page || 1; pages = data.pages || 1; canManage = data.can_manage === true;
      Object.entries({total:'total',pending:'pending','link-generated':'link_generated','default-reset':'default_reset',denied:'denied',completed:'completed'}).forEach(([id,key]) => el(id).textContent = data.summary?.[key] || 0);
      el('page-label').textContent = `${data.total || 0} solicitações • Página ${page} de ${pages}`;
      render(); status('Fila atualizada.');
    } catch (error) { if (requestVersion !== version || error.name === 'AbortError') return; el('grid').innerHTML = '<tr><td colspan="4">Não foi possível carregar a fila. Tente atualizar.</td></tr>'; status(error.message); }
    finally { if (requestVersion === version) root.setAttribute('aria-busy','false'); }
  }
  async function decide(action) {
    const item = items.find(row => row.id === selected); if (busy || !item || !canManage) return;
    busy = true; clearTimeout(timer);
    const text = {generate_link:'Gerar um link de redefinição',reset_default:'Substituir a senha atual por uma senha temporária',deny:'Negar a solicitação'}[action];
    root.querySelectorAll('button,select,input,textarea').forEach(control => control.disabled = true);
    try {
      const confirmed = await window.confirmDialog(`${text} para ${item.requester_name || item.requester_username} (${item.requester_username})?`);
      if (!confirmed) return;
      const payload = await json(`${root.dataset.listUrl}/${encodeURIComponent(item.id)}/decision`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,notes:notes.get(item.id) || ''})});
      notes.delete(item.id);
      await load();
      if (payload.temporary_password || payload.reset_url) {
        const isLink = Boolean(payload.reset_url);
        el('secret-title').textContent = isLink ? 'Link de redefinição gerado' : 'Senha temporária gerada';
        el('secret-label').textContent = isLink ? 'Link de redefinição' : 'Senha temporária';
        el('secret-info').textContent = isLink ? `Entregue ao usuário por um canal seguro. Validade: ${date(payload.expires_at)}.` : 'Entregue ao usuário por um canal seguro. A senha não poderá ser consultada novamente aqui.';
        el('secret').value = payload.reset_url || payload.temporary_password;
        el('secret-dialog').showModal();
      }
      if (payload.reset_url && items.some(row => row.id === item.id)) { selected = item.id; render(); }
      if (action === 'generate_link' && payload.email_enviado) notify('success', `Link gerado e enviado para ${payload.email_destino}.`);
      else if (action === 'generate_link' && payload.email_aviso) notify('warning', `Link gerado. ${payload.email_aviso}`);
      else notify('success', action === 'generate_link' ? 'Link gerado com sucesso.' : 'Solicitação atendida.');
    } catch (error) { notify('error', error.message); }
    finally { busy = false; root.querySelectorAll('button,select,input,textarea').forEach(control => control.disabled = false); el('prev').disabled = page <= 1; el('next').disabled = page >= pages; }
  }
  root.addEventListener('input', event => { if (event.target.id === 'prr-notes') notes.set(selected,event.target.value); });
  root.addEventListener('click', async event => {
    const button = event.target.closest('button'); if (!button || busy) return;
    if (button.dataset.select) {
      selected = Number(button.dataset.select); render();
      if (window.matchMedia('(max-width: 1100px)').matches) el('detail').scrollIntoView({behavior:'smooth',block:'start'});
    }
    if (button.dataset.action) await decide(button.dataset.action);
    if (button.dataset.copy) { const copied = await copy(button.dataset.copy); notify(copied ? 'success':'error',copied ? 'Link copiado.':'Não foi possível copiar. Selecione o link e copie manualmente.'); }
  });
  const tabs = [...root.querySelectorAll('.prr-scope')];
  tabs.forEach((tab,index) => {
    tab.addEventListener('click', () => { if (busy) return; scope = tab.dataset.scope; page = 1; filterOptions(); tabs.forEach(other => {other.classList.toggle('tab-active',other === tab);other.setAttribute('aria-selected',String(other === tab));other.tabIndex = other === tab ? 0 : -1;}); load(); });
    tab.addEventListener('keydown', event => { if (['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) {event.preventDefault(); const next = tabs[event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + 1) % tabs.length]; next.focus(); next.click();} });
  });
  el('search').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => {page = 1; load();},300); });
  ['filter','size'].forEach(id => el(id).addEventListener('change', () => {page = 1;load();}));
  el('refresh').addEventListener('click',load);
  el('prev').addEventListener('click', () => {page--;load();}); el('next').addEventListener('click', () => {page++;load();});
  el('close-secret').addEventListener('click', () => el('secret-dialog').close());
  el('secret-dialog').addEventListener('close', () => {el('secret').value = '';});
  el('copy-secret').addEventListener('click', async () => {const copied = await copy(el('secret').value); notify(copied ? 'success':'error',copied ? 'Copiado para a área de transferência.':'Não foi possível copiar. Selecione o valor e copie manualmente.');});
  filterOptions(); load();
});
