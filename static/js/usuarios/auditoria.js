(() => {
  const root = document.getElementById('audit-root');
  if (!root) return;
  const form = document.getElementById('audit-filters');
  const tbody = document.querySelector('#audit-table tbody');
  const statusEl = document.getElementById('audit-status');
  const pageEl = document.getElementById('audit-page');
  const prevBtn = document.getElementById('audit-prev');
  const nextBtn = document.getElementById('audit-next');
  const exportBtn = document.getElementById('audit-export');
  const kpi = {
    total: document.getElementById('audit-kpi-total'),
    download: document.getElementById('audit-kpi-download'),
    del: document.getElementById('audit-kpi-delete'),
    denied: document.getElementById('audit-kpi-denied'),
  };
  const state = { page: 1, pages: 1, loading: false };
  const RESULT_BADGE = { sucesso: 'badge-success', negado: 'badge-error', falha: 'badge-warning', erro: 'badge-error' };
  const RESULT_LABEL = { sucesso: 'Sucesso', negado: 'Negado', falha: 'Falha', erro: 'Erro' };

  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (n) => Number(n || 0).toLocaleString('pt-BR');
  const toast = (kind, msg) => (window.showToast ? window.showToast(kind, msg) : null);

  function isoDaysAgo(days) {
    const d = new Date();
    d.setDate(d.getDate() - days);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  function params(extra = {}) {
    const p = new URLSearchParams();
    new FormData(form).forEach((v, k) => { if (String(v).trim()) p.set(k, String(v).trim()); });
    Object.entries(extra).forEach(([k, v]) => p.set(k, v));
    return p;
  }

  function updateExportLink() {
    exportBtn.href = `${root.dataset.exportUrl}?${params().toString()}`;
  }

  function renderRows(items) {
    if (!items.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="py-10 text-center text-base-content/55">Nenhum evento para os filtros selecionados.</td></tr>';
      return;
    }
    tbody.innerHTML = items.map((it) => {
      const user = it.nome
        ? `${esc(it.nome)}<span class="audit-sub">${esc(it.matricula)}</span>`
        : (esc(it.matricula) || '<span class="text-base-content/45">Não identificado</span>');
      const query = it.consulta ? `?${esc(it.consulta)}` : '';
      const detail = it.detalhe ? `<span class="audit-sub">${esc(it.detalhe)}</span>` : '';
      return `<tr>
        <td class="whitespace-nowrap">${esc(it.data_hora)}</td>
        <td>${user}</td>
        <td>${esc(it.categoria_label)}<span class="audit-sub"><span class="badge badge-xs ${RESULT_BADGE[it.resultado] || 'badge-ghost'}">${esc(RESULT_LABEL[it.resultado] || it.resultado)}</span> ${esc(it.metodo)} ${esc(it.status)}</span></td>
        <td>${esc(it.pagina)}</td>
        <td><span class="audit-path">${esc(it.caminho)}${query}</span>${detail}</td>
        <td class="whitespace-nowrap">${esc(it.ip)}</td>
      </tr>`;
    }).join('');
  }

  async function load(page = 1) {
    if (state.loading) return;
    state.loading = true;
    statusEl.textContent = 'Buscando dados...';
    updateExportLink();
    try {
      const resp = await fetch(`${root.dataset.apiUrl}?${params({ page, per_page: 50 }).toString()}`, {
        headers: { Accept: 'application/json' }, cache: 'no-store',
      });
      const data = await resp.json().catch(() => ({ ok: false, error: 'Resposta inválida do servidor.' }));
      if (!resp.ok || !data.ok) throw new Error(data.error || `Erro ${resp.status}`);
      state.page = data.page;
      state.pages = data.pages;
      renderRows(data.items);
      const r = data.resumo || {};
      kpi.total.textContent = fmt(data.total);
      kpi.download.textContent = fmt((r.download || 0) + (r.visualizacao || 0));
      kpi.del.textContent = fmt(r.exclusao || 0);
      kpi.denied.textContent = fmt((r.acesso_negado || 0) + (r.login_falha || 0) + (r.login_bloqueado || 0) + (r.login_pendente || 0));
      pageEl.textContent = `${data.page} / ${data.pages}`;
      prevBtn.disabled = data.page <= 1;
      nextBtn.disabled = data.page >= data.pages;
      statusEl.textContent = `${fmt(data.total)} evento(s) · ${fmt(data.items.length)} nesta página`;
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="6" class="py-10 text-center text-error">${esc(err.message || 'Falha ao carregar.')}</td></tr>`;
      statusEl.textContent = 'Falha ao carregar.';
      toast('error', err.message || 'Falha ao carregar a auditoria.');
    } finally {
      state.loading = false;
    }
  }

  let timer = null;
  form.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => load(1), 350); });
  form.addEventListener('submit', (e) => { e.preventDefault(); load(1); });
  document.getElementById('audit-clear').addEventListener('click', () => {
    form.reset();
    form.elements.de.value = isoDaysAgo(7);
    load(1);
  });
  document.getElementById('audit-refresh').addEventListener('click', () => load(state.page));
  prevBtn.addEventListener('click', () => { if (state.page > 1) load(state.page - 1); });
  nextBtn.addEventListener('click', () => { if (state.page < state.pages) load(state.page + 1); });

  form.elements.de.value = isoDaysAgo(7);
  load(1);
})();
