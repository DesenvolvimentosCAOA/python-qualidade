(function () {
  'use strict';
  const root = document.getElementById('chamados-gestao');
  if (!root) return;

  // A URL de atualização vem com id 0 só para o url_for; o id real troca o último segmento.
  const updateUrl = (id) => root.dataset.updateUrl.replace(/\/0\/atualizar$/, `/${id}/atualizar`);
  const deleteUrl = (id) => root.dataset.deleteUrl.replace(/\/0\/excluir$/, `/${id}/excluir`);
  const dataUrl = root.dataset.dataUrl;
  const replyUrl = (id) => root.dataset.replyUrl.replace(/\/0\/responder$/, `/${id}/responder`);
  const seenUrl = (id) => root.dataset.replyUrl.replace(/\/0\/responder$/, `/${id}/visto`);
  const maxFiles = Number(root.dataset.maxFiles || 5);
  const maxMb = Number(root.dataset.maxMb || 15);
  const el = {
    kpis: root.querySelector('[data-kpis]'),
    groups: root.querySelector('[data-groups]'),
    count: root.querySelector('[data-count]'),
    filters: Array.from(root.querySelectorAll('[data-f]')),
    views: Array.from(root.querySelectorAll('[data-views] [data-view]')),
    dialog: root.querySelector('[data-dialog]'),
    dForm: root.querySelector('[data-d-form]'),
    dSave: root.querySelector('[data-d-save]'),
    dTitle: root.querySelector('[data-d-title]'),
    dMeta: root.querySelector('[data-d-meta]'),
    dDesc: root.querySelector('[data-d-desc]'),
    dHistory: root.querySelector('[data-d-history]'),
    dReply: root.querySelector('[data-d-reply]'),
    dSend: root.querySelector('[data-d-send]'),
    dPedido: root.querySelector('[data-d-pedido]'),
    dMsgWrap: root.querySelector('[data-d-msg-wrap]'),
  };
  const options = JSON.parse(document.getElementById('chamados-options').textContent || '{}');
  const state = { view: 'lista', items: [], current: null };

  const STATUS_CLASS = { ABERTO: 'badge-info', EM_ANDAMENTO: 'badge-warning', AGUARDANDO_INFO: 'badge-secondary', FINALIZADO: 'badge-success' };
  const fmtSize = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
  const attachments = (list) => (list && list.length
    ? `<div class="mt-1 flex flex-wrap gap-2">${list.map((a) => `<a class="btn btn-xs btn-outline" target="_blank" rel="noopener" href="${esc(a.url)}"><i class="bi bi-paperclip" aria-hidden="true"></i> ${esc(a.nome)} <span class="opacity-60">(${fmtSize(a.tamanho)})</span></a>`).join('')}</div>` : '');
  const PRIORIDADE_CLASS = { GESTAO: 'badge-secondary', URGENTE: 'badge-error', ALTA: 'badge-warning', MEDIA: 'badge-info', BAIXA: 'badge-ghost' };

  const toast = (kind, msg) => (window.showToast ? window.showToast(kind, msg) : console.log(kind, msg));
  const esc = window.QAPP.esc;
  const fmtDate = (iso) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '—');
  const fmtDateTime = (iso) => (iso && iso.length >= 16 ? `${fmtDate(iso)} ${iso.slice(11, 16)}` : fmtDate(iso));
  const labelOf = (list, value) => (list.find((x) => x.value === value) || {}).label || value;

  async function api(url, options_) {
    const res = await fetch(url, {
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Content-Type': 'application/json', Accept: 'application/json' },
      ...options_,
    });
    let json = {};
    try { json = await res.json(); } catch (_e) { /* sem corpo JSON */ }
    if (!res.ok || json.ok === false) throw new Error(json.error || `Erro ${res.status}`);
    return json;
  }

  function params() {
    const p = new URLSearchParams();
    el.filters.forEach((f) => p.set(f.dataset.f, f.value));
    return p;
  }

  function kpi(label, value, tone, icon, desc) {
    return `<article class="qk" data-tone="${esc((tone || 'tone-primary').replace('tone-', ''))}">
      <span class="qk-label"><i class="bi ${icon}" aria-hidden="true"></i>${esc(label)}</span><strong class="qk-value">${esc(value)}</strong>
      <small class="qk-hint">${esc(desc)}</small></article>`;
  }

  function renderKpis(s) {
    el.kpis.innerHTML = [
      kpi('Abertos', s.por_status.ABERTO || 0, '', 'bi-inbox'),
      kpi('Em andamento', s.por_status.EM_ANDAMENTO || 0, '', 'bi-gear'),
      kpi('Aguardando solicitante', s.por_status.AGUARDANDO_INFO || 0, '', 'bi-hourglass-split'),
      kpi('Não lidos', s.nao_lidos || 0, (s.nao_lidos ? 'tone-warning' : ''), 'bi-envelope-exclamation'),
      kpi('Respondidos (a tratar)', s.respondidos || 0, (s.respondidos ? 'tone-warning' : ''), 'bi-reply'),
      kpi('Finalizados', s.por_status.FINALIZADO || 0, 'tone-success', 'bi-check2-circle'),
      kpi('Urgentes pendentes', s.urgentes_abertos || 0, (s.urgentes_abertos ? 'tone-error' : ''), 'bi-exclamation-octagon'),
      kpi('Com previsão vencida', s.atrasados || 0, (s.atrasados ? 'tone-warning' : ''), 'bi-calendar-x'),
    ].join('');
  }

  function row(item) {
    const previsao = item.previsao_fim
      ? `<span class="${item.atrasado ? 'text-error font-semibold' : ''}">${fmtDate(item.previsao_fim)}</span>` : '<span class="opacity-50">—</span>';
    return `<tr class="hover cursor-pointer" data-open="${esc(item.id)}">
      <td class="font-mono">#${esc(item.id)}</td>
      <td class="max-w-xs"><div class="truncate font-semibold">${esc(item.titulo)}</div><div class="truncate text-xs opacity-60">${esc(item.area)}</div></td>
      <td>${esc(item.tipo_label)}</td>
      <td><span class="badge ${PRIORIDADE_CLASS[item.prioridade] || ''}">${esc(item.prioridade_label)}</span></td>
      <td><span class="badge ${STATUS_CLASS[item.status] || ''}">${esc(item.status_label)}</span>${item.respondido ? ' <span class="badge badge-accent">Nova resposta</span>' : ''}${item.nao_lido ? ' <span class="badge badge-error badge-outline">Não lido</span>' : ''}</td>
      <td>${fmtDateTime(item.aberto_em)}</td>
      <td>${previsao}</td>
      <td>${esc(item.solicitante_nome || item.solicitante)}<div class="text-xs opacity-60">${esc(item.solicitante_setor)}</div>${item.para_terceiro ? `<div class="text-xs opacity-60">aberto por ${esc(item.aberto_por_nome || item.aberto_por)}</div>` : ''}</td>
    </tr>`;
  }

  function table(items) {
    return `<div class="ust-table-wrap"><table class="table table-sm ust-table">
      <thead><tr><th>ID</th><th>Chamado</th><th>Tipo</th><th>Prioridade</th><th>Status</th><th>Aberto em</th><th>Previsão</th><th>Solicitante</th></tr></thead>
      <tbody>${items.map(row).join('')}</tbody></table></div>`;
  }

  function section(title, items) {
    return `<section><h2 class="ch-group-title">${esc(title)} <span class="badge badge-ghost">${items.length}</span></h2>${table(items)}</section>`;
  }

  function groupBy(items, keyFn) {
    const map = new Map();
    items.forEach((item) => {
      const key = keyFn(item);
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(item);
    });
    return map;
  }

  function render() {
    const items = state.items;
    if (!items.length) {
      el.groups.innerHTML = '<p class="m-0 p-6 text-center text-sm opacity-70">Nenhum chamado para esses filtros.</p>';
      return;
    }
    if (state.view === 'data') {
      const map = groupBy(items, (i) => (i.aberto_em || '').slice(0, 10));
      el.groups.innerHTML = [...map.entries()].map(([d, list]) => section(fmtDate(d), list)).join('');
    } else if (state.view === 'tipo') {
      const map = groupBy(items, (i) => i.tipo);
      el.groups.innerHTML = options.tipos.filter((t) => map.has(t.value)).map((t) => section(t.label, map.get(t.value))).join('');
    } else if (state.view === 'urgencia') {
      const map = groupBy(items, (i) => i.prioridade);
      const order = ['GESTAO', 'URGENTE', 'ALTA', 'MEDIA', 'BAIXA'];
      el.groups.innerHTML = order.filter((p) => map.has(p)).map((p) => section(labelOf(options.prioridades, p), map.get(p))).join('');
    } else {
      el.groups.innerHTML = table(items);
    }
  }

  async function load() {
    try {
      const { items, summary, truncated } = await api(`${dataUrl}?${params()}`);
      state.items = items;
      renderKpis(summary);
      el.count.textContent = `${items.length} chamado(s)${truncated ? ' — mostrando o limite máximo; refine os filtros' : ''}`;
      render();
    } catch (err) {
      toast('error', err.message);
    }
  }

  function openDialog(id) {
    const item = state.items.find((i) => String(i.id) === String(id));
    if (!item) return;
    state.current = item;
    el.dTitle.textContent = `#${item.id} · ${item.titulo}`;
    el.dMeta.textContent = `${item.tipo_label} · aberto em ${fmtDateTime(item.aberto_em)} ${item.para_terceiro ? `por ${item.aberto_por_nome || item.aberto_por} para` : 'por'} ${item.solicitante_nome || item.solicitante}${item.solicitante_setor ? ` (${item.solicitante_setor})` : ''}${item.area ? ` · ${item.area}` : ''}`;
    el.dDesc.textContent = item.descricao;
    ['status', 'prioridade', 'tipo', 'previsao_fim', 'resposta'].forEach((name) => { el.dForm.elements[name].value = item[name] || ''; });
    el.dForm.elements.mensagem.value = '';
    if (item.aguardando_usuario && item.pedido_info) {
      el.dPedido.innerHTML = `<div class="text-xs font-bold uppercase text-secondary">Aguardando o solicitante</div><div class="mt-1 whitespace-pre-line">${esc(item.pedido_info)}</div>`;
      el.dPedido.classList.remove('hidden');
    } else {
      el.dPedido.classList.add('hidden');
    }
    syncMensagem();
    renderThread(item);
    el.dReply.reset();
    if (item.nao_lido) {
      item.nao_lido = false;
      api(seenUrl(item.id), { method: 'POST' }).then(() => load()).catch(() => {});
    }
    el.dialog.showModal();
  }

  const MENSAGENS = { RESPOSTA: 'Solicitante', MENSAGEM: 'Atendimento', SOLICITACAO: 'Atendimento · pedido de informações' };
  function renderThread(item) {
    el.dHistory.innerHTML = (item.historico || []).slice().reverse().map((h) => {
      if (MENSAGENS[h.evento]) {
        const fromRequester = h.evento === 'RESPOSTA';
        return `<li class="chat ${fromRequester ? 'chat-start' : 'chat-end'} list-none">
          <div class="chat-header text-xs opacity-70">${esc(h.por)} · ${fmtDateTime(h.em)} · ${esc(MENSAGENS[h.evento])}</div>
          <div class="chat-bubble ${fromRequester ? '' : (h.evento === 'SOLICITACAO' ? 'chat-bubble-secondary' : 'chat-bubble-primary')} whitespace-pre-line break-words text-sm">${esc(h.detalhe)}${attachments(h.anexos)}</div></li>`;
      }
      return `<li class="text-center text-xs opacity-60 list-none"><span>${fmtDateTime(h.em)}</span> · <strong>${esc(h.evento)}</strong> ${esc(h.detalhe)} <span>(${esc(h.por)})</span>${attachments(h.anexos)}</li>`;
    }).join('');
    el.dHistory.scrollTop = el.dHistory.scrollHeight;
  }

  el.dReply.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    if (!state.current) return;
    const files = Array.from(el.dReply.elements.arquivos.files || []);
    if (files.length > maxFiles) { toast('error', `Envie no máximo ${maxFiles} arquivos.`); return; }
    const big = files.find((f) => f.size > maxMb * 1048576);
    if (big) { toast('error', `"${big.name}" passa de ${maxMb} MB.`); return; }
    const id = state.current.id;
    el.dSend.disabled = true;
    try {
      const form = new FormData(el.dReply);
      if (!el.dReply.elements.pedir_info.checked) form.delete('pedir_info');
      const res = await fetch(replyUrl(id), { method: 'POST', credentials: 'same-origin', body: form,
        headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' } });
      const json = await res.json().catch(() => ({}));
      if (!res.ok || json.ok === false) throw new Error(json.error || `Erro ${res.status}`);
      toast('success', 'Mensagem enviada ao solicitante.');
      el.dialog.close();
      load();
    } catch (err) {
      toast('error', err.message);
    } finally {
      el.dSend.disabled = false;
    }
  });

  // O campo de mensagem só aparece (e é obrigatório) ao devolver o chamado ao solicitante.
  function syncMensagem() {
    const ask = el.dForm.elements.status.value === 'AGUARDANDO_INFO';
    const changing = ask && !(state.current && state.current.aguardando_usuario);
    el.dMsgWrap.classList.toggle('hidden', !changing);
    el.dForm.elements.mensagem.required = changing;
  }
  el.dForm.elements.status.addEventListener('change', syncMensagem);

  el.groups.addEventListener('click', (ev) => {
    const tr = ev.target.closest('[data-open]');
    if (tr) openDialog(tr.dataset.open);
  });
  root.querySelector('[data-d-close]').addEventListener('click', () => el.dialog.close());

  const deleteBtn = root.querySelector('[data-d-delete]');
  if (deleteBtn) {
    deleteBtn.addEventListener('click', async () => {
      if (!state.current) return;
      const { id, titulo } = state.current;
      const ok = typeof window.confirmDialog === 'function'
        ? await window.confirmDialog(`Excluir o chamado #${id} (${titulo})? O histórico e os anexos também serão apagados e não há como desfazer.`)
        : false;
      if (!ok) return;
      deleteBtn.disabled = true;
      try {
        await api(deleteUrl(id), { method: 'POST', body: '{}' });
        toast('success', `Chamado #${id} excluído.`);
        el.dialog.close();
        load();
      } catch (err) {
        toast('error', err.message);
      } finally {
        deleteBtn.disabled = false;
      }
    });
  }

  el.dForm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    if (!state.current) return;
    const body = Object.fromEntries(new FormData(el.dForm).entries());
    el.dSave.disabled = true;
    try {
      const { changed } = await api(updateUrl(state.current.id), { method: 'POST', body: JSON.stringify(body) });
      toast('success', changed ? 'Chamado atualizado.' : 'Nada mudou.');
      el.dialog.close();
      load();
    } catch (err) {
      toast('error', err.message);
    } finally {
      el.dSave.disabled = false;
    }
  });

  let timer;
  el.filters.forEach((f) => {
    f.addEventListener(f.tagName === 'INPUT' && f.type === 'text' ? 'input' : 'change', () => {
      clearTimeout(timer);
      timer = setTimeout(load, f.tagName === 'INPUT' && f.type === 'text' ? 250 : 0);
    });
  });
  el.views.forEach((btn) => btn.addEventListener('click', () => {
    state.view = btn.dataset.view;
    el.views.forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    render();
  }));

  const refresh = root.querySelector('[data-refresh]');
  if (refresh) refresh.addEventListener('click', load);

  load();
})();
