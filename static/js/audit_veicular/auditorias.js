(function () {
  'use strict';
  const root = document.getElementById('aud-auditorias');
  if (!root) return;
  const { esc, toast, fmtDate, api, kpi, fotoVeiculo } = window.AUD;
  const el = {
    kpis: root.querySelector('[data-kpis]'), grade: root.querySelector('[data-grade]'), paginas: root.querySelector('[data-paginas]'),
    status: root.querySelector('[data-status]'), q: root.querySelector('[data-q]'), cod: root.querySelector('[data-cod]'),
    dialog: root.querySelector('[data-dialog]'), novo: root.querySelector('[data-novo]'),
  };
  const state = { pagina: 1, cad: null };
  const veiculoUrl = (id) => root.dataset.veiculoUrl.replace(/\/0$/, `/${id}`);

  function render(d) {
    el.kpis.innerHTML = [
      kpi('Auditorias', d.resumo.todas, 'primary', 'bi-clipboard2-check'),
      kpi('Abertas', d.resumo.abertas, d.resumo.abertas ? 'warning' : '', 'bi-unlock'),
      kpi('Fechadas', d.resumo.fechadas, 'success', 'bi-lock'),
    ].join('');
    el.grade.innerHTML = d.items.map((a) => `<a class="aud-card" href="${veiculoUrl(a.veiculo_id)}">
      <span class="aud-card-topo"><span class="aud-barcode">${esc(a.barcode)}</span>
        <span class="badge ${a.status === 'ABERTA' ? 'badge-warning' : 'badge-success'}">${a.status === 'ABERTA' ? 'Aberta' : 'Fechada'}</span></span>
      <span class="text-sm font-semibold">${esc(a.nome_comercial)} <small class="opacity-60">${esc(a.modelo_codigo)} · ${esc(a.cor_codigo || '-')}</small></span>
      <span class="aud-foto">${fotoVeiculo(root.dataset.frota, a.modelo_codigo, a.cor_codigo)}</span>
      <span class="aud-card-rodape"><span>${fmtDate(a.data_auditoria)} · ${esc(a.fase)}</span><span><b>${a.score}</b> pts · nota ${a.nota}</span></span>
      ${a.rascunhos ? `<span class="badge badge-outline badge-sm">${a.rascunhos} defeito(s) falado(s) a completar</span>` : ''}
    </a>`).join('') || '<p class="aud-vazio">Nenhum veículo encontrado.</p>';
    const ultima = Math.max(1, Math.ceil(d.total / d.por_pagina));
    el.paginas.innerHTML = d.total ? `<span>${(d.pagina - 1) * d.por_pagina + 1} a ${Math.min(d.pagina * d.por_pagina, d.total)} de ${d.total}</span>
      <button type="button" class="btn btn-outline btn-xs" data-pag="${d.pagina - 1}" ${d.pagina <= 1 ? 'disabled' : ''} aria-label="Página anterior">‹</button>
      <span>${d.pagina} / ${ultima}</span>
      <button type="button" class="btn btn-outline btn-xs" data-pag="${d.pagina + 1}" ${d.pagina >= ultima ? 'disabled' : ''} aria-label="Próxima página">›</button>` : '';
  }

  async function load(pagina) {
    state.pagina = pagina || state.pagina;
    const p = new URLSearchParams({ pagina: state.pagina, status: el.status.value, q: el.q.value });
    try { render(await api(`${root.dataset.api}?${p}`)); } catch (err) { toast('error', err.message); }
  }

  async function cadastros() {
    if (!state.cad) state.cad = await api(root.dataset.cadastrosUrl);
    return state.cad;
  }

  async function abrir(codigo, extra) {
    const r = await api(root.dataset.abrirUrl, { method: 'POST', body: JSON.stringify({ barcode: codigo, ...extra }) });
    window.location.href = veiculoUrl(r.veiculo_id);
  }

  el.novo.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const dados = Object.fromEntries(new FormData(el.novo).entries());
    try { await abrir(dados.barcode, dados); } catch (err) { toast('error', err.message); }
  });
  root.querySelector('[data-fechar]').addEventListener('click', () => el.dialog.close());

  root.querySelector('[data-busca]').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const codigo = el.cod.value.trim();
    if (!codigo) return;
    try {
      const cad = await cadastros();
      const achado = await api(`${root.dataset.api}?q=${encodeURIComponent(codigo)}`);
      const exato = achado.items.find((a) => a.barcode === codigo.toUpperCase() || a.vin === codigo.toUpperCase());
      if (exato) { window.location.href = veiculoUrl(exato.veiculo_id); return; }
      const opcoes = (lista, rotulo) => lista.map((x) => `<option value="${esc(x.codigo)}">${esc(rotulo(x))}</option>`).join('');
      el.novo.querySelector('[data-modelos]').innerHTML = '<option value="">Selecione…</option>' + opcoes(cad.modelos, (m) => `${m.nome_comercial} (${m.codigo})`);
      el.novo.querySelector('[data-cores]').innerHTML = '<option value="">Não informada</option>' + opcoes(cad.cores, (c) => c.codigo);
      el.novo.querySelector('[data-fases]').innerHTML = cad.fases.map((f) => `<option ${f === 'SOP' ? 'selected' : ''}>${f}</option>`).join('');
      el.novo.elements.barcode.value = codigo.toUpperCase();
      root.querySelector('[data-novo-msg]').textContent = 'Veículo não encontrado. Informe os dados para abrir a auditoria dele.';
      el.dialog.showModal();
    } catch (err) { toast('error', err.message); }
  });

  el.paginas.addEventListener('click', (ev) => { const b = ev.target.closest('[data-pag]'); if (b) load(Number(b.dataset.pag)); });
  el.status.addEventListener('change', () => load(1));
  let timer;
  el.q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => load(1), 250); });
  root.querySelector('[data-refresh]').addEventListener('click', () => load());
  cadastros().then(() => load(1)).catch((err) => toast('error', err.message));
  window.AUD.iniciarIdioma(root);
}());
