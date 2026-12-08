(function () {
  'use strict';
  const root = document.getElementById('chamados');
  if (!root) return;

  const urls = {
    data: root.dataset.dataUrl,
    create: root.dataset.createUrl,
    reply: (id) => root.dataset.replyUrl.replace(/\/0\/responder$/, `/${id}/responder`),
    seen: (id) => root.dataset.replyUrl.replace(/\/0\/responder$/, `/${id}/visto`),
    users: root.dataset.usersUrl,
  };
  const limits = { anexos: Number(root.dataset.maxFiles || 5), mb: Number(root.dataset.maxMb || 15) };
  const els = {
    form: root.querySelector('[data-form]'),
    submit: root.querySelector('[data-submit]'),
    list: root.querySelector('[data-list]'),
    empty: root.querySelector('[data-empty]'),
    filters: Array.from(root.querySelectorAll('[data-filters] [data-status]')),
    target: root.querySelector('[data-target]'),
    targetQ: root.querySelector('[data-target-q]'),
    targetList: root.querySelector('[data-target-list]'),
    targetChip: root.querySelector('[data-target-chip]'),
  };
  const state = { status: '' };

  const STATUS_CLASS = { ABERTO: 'badge-info', EM_ANDAMENTO: 'badge-warning', AGUARDANDO_INFO: 'badge-secondary', FINALIZADO: 'badge-success' };
  const PRIORIDADE_CLASS = { GESTAO: 'badge-secondary', URGENTE: 'badge-error', ALTA: 'badge-warning', MEDIA: 'badge-info', BAIXA: 'badge-ghost' };

  const toast = (kind, msg) => (window.showToast ? window.showToast(kind, msg) : console.log(kind, msg));
  const esc = window.QAPP.esc;
  const fmtDate = (iso) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '—');
  const fmtDateTime = (iso) => (iso && iso.length >= 16 ? `${fmtDate(iso)} ${iso.slice(11, 16)}` : fmtDate(iso));
  const fmtSize = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

  async function api(url, options) {
    const res = await fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' }, ...options });
    let json = {};
    try { json = await res.json(); } catch (_e) { /* sem corpo JSON */ }
    if (!res.ok || json.ok === false) throw new Error(json.error || `Erro ${res.status}`);
    return json;
  }
  const apiJson = (url, body) => api(url, {
    method: 'POST', body: JSON.stringify(body),
    headers: { 'X-Requested-With': 'XMLHttpRequest', 'Content-Type': 'application/json', Accept: 'application/json' },
  });

  const attachments = (list) => (list && list.length
    ? `<div class="mt-1 flex flex-wrap gap-2">${list.map((a) => `<a class="btn btn-xs btn-outline" target="_blank" rel="noopener" href="${esc(a.url)}"><i class="bi bi-paperclip" aria-hidden="true"></i> ${esc(a.nome)} <span class="opacity-60">(${fmtSize(a.tamanho)})</span></a>`).join('')}</div>` : '');

  const MENSAGENS = { RESPOSTA: 'Solicitante', MENSAGEM: 'Atendimento', SOLICITACAO: 'Atendimento · pedido de informações' };

  function authorName(item, id) {
    if (id === item.solicitante) return item.solicitante_nome || id;
    if (id === item.aberto_por) return item.aberto_por_nome || id;
    return `Atendimento (${id})`;
  }

  function thread(item) {
    return (item.historico || []).slice().reverse().map((h) => {
      if (MENSAGENS[h.evento]) {
        const mine = h.por === item.eu;
        return `<li class="chat ${mine ? 'chat-end' : 'chat-start'} list-none">
          <div class="chat-header text-xs opacity-70">${esc(authorName(item, h.por))} · ${fmtDateTime(h.em)} · ${esc(MENSAGENS[h.evento])}</div>
          <div class="chat-bubble ${mine ? 'chat-bubble-primary' : (h.evento === 'SOLICITACAO' ? 'chat-bubble-secondary' : '')} whitespace-pre-line break-words text-sm">${esc(h.detalhe)}${attachments(h.anexos)}</div></li>`;
      }
      return `<li class="text-center text-xs opacity-60 list-none"><span>${fmtDateTime(h.em)}</span> · <strong>${esc(h.evento)}</strong> ${esc(h.detalhe)}${attachments(h.anexos)}</li>`;
    }).join('');
  }

  function composer(item) {
    const waiting = item.aguardando_usuario;
    return `
      <form data-reply="${esc(item.id)}" class="mt-3 flex flex-col gap-2 rounded-md border ${waiting ? 'border-secondary/60 bg-secondary/10' : 'border-base-300'} p-3" autocomplete="off">
        ${waiting ? `<div><div class="text-xs font-bold uppercase text-secondary">O atendimento precisa de mais informações</div><p class="m-0 mt-1 whitespace-pre-line text-sm">${esc(item.pedido_info)}</p></div>` : ''}
        <textarea class="textarea textarea-bordered min-h-20 w-full" name="texto" required minlength="3" maxlength="2000"
                  placeholder="${waiting ? 'Escreva a sua resposta...' : 'Escreva uma mensagem ou envie mais informações...'}"></textarea>
        <label class="flex flex-col gap-1 text-xs">
          <span class="font-semibold">Anexos (opcional): JPG, PNG, GIF, WEBP ou PDF — até ${limits.anexos} arquivos de ${limits.mb} MB</span>
          <input type="file" name="arquivos" multiple accept=".jpg,.jpeg,.png,.gif,.webp,.pdf,image/*,application/pdf" class="file-input file-input-bordered file-input-sm w-full">
        </label>
        <div><button type="submit" class="btn ${waiting ? 'btn-secondary' : 'btn-primary'} btn-sm"><i class="bi bi-reply" aria-hidden="true"></i> ${waiting ? 'Enviar resposta' : 'Enviar mensagem'}</button></div>
      </form>`;
  }

  function card(item) {
    const previsao = item.previsao_fim
      ? `<span class="${item.atrasado ? 'text-error font-semibold' : ''}">${fmtDate(item.previsao_fim)}${item.atrasado ? ' (atrasada)' : ''}</span>`
      : '<span class="opacity-60">a definir</span>';
    const finalizado = item.status === 'FINALIZADO' && item.finalizado_em
      ? `<div><span class="opacity-60">Finalizado em:</span> ${fmtDateTime(item.finalizado_em)}</div>` : '';
    const resposta = item.resposta
      ? `<div class="mt-3 rounded-md border border-base-300 bg-base-200/60 p-3 text-sm"><div class="mb-1 text-xs font-bold uppercase opacity-60">Parecer</div>${esc(item.resposta).replace(/\n/g, '<br>')}</div>` : '';
    const conversa = thread(item);
    const terceiro = item.para_terceiro
      ? `<div class="mt-1 text-sm"><span class="opacity-60">Aberto por:</span> ${esc(item.aberto_por_nome || item.aberto_por)} <span class="opacity-60">para</span> ${esc(item.solicitante_nome || item.solicitante)}</div>` : '';
    return `
      <article class="rounded-lg border p-4 ${item.aguardando_usuario ? 'border-secondary' : (item.nao_lido ? 'border-accent' : 'border-base-300')}">
        <div class="flex flex-wrap items-center gap-2">
          <span class="font-mono text-sm opacity-60">#${esc(item.id)}</span>
          <h3 class="m-0 min-w-0 break-words text-base font-semibold">${esc(item.titulo)}</h3>
          <span class="badge ${STATUS_CLASS[item.status] || ''}">${esc(item.status_label)}</span>
          <span class="badge ${PRIORIDADE_CLASS[item.prioridade] || ''}">${esc(item.prioridade_label)}</span>
          <span class="badge badge-outline">${esc(item.tipo_label)}</span>
          ${item.nao_lido ? '<span class="badge badge-accent">Nova mensagem</span>' : ''}
        </div>
        <div class="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          <div><span class="opacity-60">Aberto em:</span> ${fmtDateTime(item.aberto_em)}</div>
          <div><span class="opacity-60">Previsão de finalização:</span> ${previsao}</div>
          ${finalizado}
        </div>
        ${item.area ? `<div class="mt-1 text-sm"><span class="opacity-60">Área:</span> ${esc(item.area)}</div>` : ''}
        ${terceiro}
        <p class="mb-0 mt-3 whitespace-pre-line break-words text-sm">${esc(item.descricao)}</p>
        ${resposta}
        ${conversa ? `<div class="mt-3"><div class="mb-1 text-xs font-bold uppercase opacity-60">Conversa e histórico</div><ul class="m-0 space-y-2 p-0">${conversa}</ul></div>` : ''}
        ${item.status !== 'FINALIZADO' ? composer(item) : ''}
      </article>`;
  }

  async function load() {
    try {
      const params = new URLSearchParams({ status: state.status });
      const { items, counts } = await api(`${urls.data}?${params}`);
      els.list.innerHTML = items.map(card).join('');
      items.filter((i) => i.nao_lido).forEach((i) => { api(urls.seen(i.id), { method: 'POST' }).catch(() => {}); });
      els.empty.classList.toggle('hidden', items.length > 0);
      const total = Object.values(counts).reduce((a, b) => a + b, 0);
      root.querySelectorAll('[data-count]').forEach((node) => {
        const key = node.dataset.count;
        node.textContent = `(${key === 'TODOS' ? total : counts[key] || 0})`;
      });
    } catch (err) {
      toast('error', err.message);
    }
  }

  // Abrir o chamado em nome de outra pessoa: busca por nome/matrícula e seleção.
  function clearTarget() {
    els.target.value = '';
    els.targetChip.classList.add('hidden');
    els.targetChip.innerHTML = '';
    els.targetQ.classList.remove('hidden');
    els.targetQ.value = '';
    els.targetList.classList.add('hidden');
  }
  let targetTimer;
  els.targetQ.addEventListener('input', () => {
    clearTimeout(targetTimer);
    const q = els.targetQ.value.trim();
    if (q.length < 2) { els.targetList.classList.add('hidden'); return; }
    targetTimer = setTimeout(async () => {
      try {
        const { items } = await api(`${urls.users}?${new URLSearchParams({ q })}`);
        els.targetList.innerHTML = items.length
          ? items.map((u) => `<li><button type="button" data-pick="${esc(u.id)}" data-name="${esc(u.nome)}">${esc(u.nome)} <span class="opacity-60">· ${esc(u.id)}${u.setor ? ` · ${esc(u.setor)}` : ''}</span></button></li>`).join('')
          : '<li class="p-2 text-xs opacity-60">Nenhum usuário encontrado.</li>';
        els.targetList.classList.remove('hidden');
      } catch (err) { toast('error', err.message); }
    }, 250);
  });
  els.targetList.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-pick]');
    if (!btn) return;
    els.target.value = btn.dataset.pick;
    els.targetChip.innerHTML = `<span class="badge badge-primary gap-2 p-3">${esc(btn.dataset.name)} · ${esc(btn.dataset.pick)}
      <button type="button" class="btn btn-ghost btn-xs" data-clear-target aria-label="Remover usuário"><i class="bi bi-x-lg" aria-hidden="true"></i></button></span>`;
    els.targetChip.classList.remove('hidden');
    els.targetQ.classList.add('hidden');
    els.targetList.classList.add('hidden');
  });
  els.targetChip.addEventListener('click', (ev) => { if (ev.target.closest('[data-clear-target]')) clearTarget(); });

  els.filters.forEach((btn) => btn.addEventListener('click', () => {
    state.status = btn.dataset.status;
    els.filters.forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    load();
  }));

  els.form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const body = Object.fromEntries(new FormData(els.form).entries());
    body.para_usuario = els.target.value;
    els.submit.disabled = true;
    try {
      const { id } = await apiJson(urls.create, body);
      els.form.reset();
      clearTarget();
      toast('success', `Chamado #${id} aberto.`);
      load();
    } catch (err) {
      toast('error', err.message);
    } finally {
      els.submit.disabled = false;
    }
  });

  // Resposta ao pedido de informações (formulário criado dentro do card)
  els.list.addEventListener('submit', async (ev) => {
    const form = ev.target.closest('form[data-reply]');
    if (!form) return;
    ev.preventDefault();
    const files = Array.from(form.elements.arquivos.files || []);
    if (files.length > limits.anexos) { toast('error', `Envie no máximo ${limits.anexos} arquivos.`); return; }
    const big = files.find((f) => f.size > limits.mb * 1048576);
    if (big) { toast('error', `"${big.name}" passa de ${limits.mb} MB.`); return; }
    const button = form.querySelector('button[type=submit]');
    button.disabled = true;
    try {
      await api(urls.reply(form.dataset.reply), { method: 'POST', body: new FormData(form) });   // multipart: sem Content-Type manual
      toast('success', 'Mensagem enviada.');
      load();
    } catch (err) {
      toast('error', err.message);
      button.disabled = false;
    }
  });

  load();
})();
