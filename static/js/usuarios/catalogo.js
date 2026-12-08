(() => {
  const root = document.getElementById('cat-root');
  if (!root) return;
  const esc = window.QAPP.esc;
  const toast = (kind, msg) => (window.showToast ? window.showToast(kind, msg) : null);

  async function enviar(corpo) {
    const resp = await fetch(root.dataset.api, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
    const dados = await resp.json().catch(() => ({}));
    if (!resp.ok || !dados.ok) throw new Error(dados.error || 'Não foi possível salvar.');
    return dados;
  }

  const busca = root.querySelector('[data-busca]');
  const semAcento = (v) => v.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  function filtrar() {
    const termo = semAcento(busca.value.trim());
    root.querySelectorAll('[data-lista] tr').forEach((tr) => { tr.hidden = !semAcento(tr.textContent).includes(termo); });
  }
  busca.addEventListener('input', filtrar);

  function desenhar(d) {
    const linhaSimples = (tipo) => (x) => `<tr><td><b>${esc(x.valor)}</b></td><td>${esc(x.rotulo)}</td>
      <td><input type="checkbox" class="checkbox checkbox-xs" data-tipo="${tipo}" data-valor="${esc(x.valor)}" data-rotulo="${esc(x.rotulo)}" ${x.ativo ? 'checked' : ''} aria-label="Ativo"></td></tr>`;
    root.querySelector('[data-lista="setor"]').innerHTML = d.setores.map(linhaSimples('setor')).join('');
    root.querySelector('[data-lista="cargo"]').innerHTML = d.cargos.map(linhaSimples('cargo')).join('');
    root.querySelector('[data-lista="estacao"]').innerHTML = d.estacoes.map((x) => `<tr><td><b>${esc(x.estacao)}</b></td><td>${esc(x.setor)}</td>
      <td><input type="checkbox" class="checkbox checkbox-xs" data-tipo="estacao" data-estacao="${esc(x.estacao)}" data-setor="${esc(x.setor)}" ${x.ativo ? 'checked' : ''} aria-label="Ativa"></td>
      <td><button type="button" class="btn btn-ghost btn-xs text-error" data-excluir-estacao="${esc(x.estacao)}" data-setor="${esc(x.setor)}" title="Excluir estação" aria-label="Excluir ${esc(x.estacao)}"><i class="bi bi-trash3" aria-hidden="true"></i></button></td></tr>`).join('');
    const comEstacoes = [...new Set(d.estacoes.map((x) => x.setor))];
    const ex = root.querySelector('[data-excluir-setor]');
    const exAtual = ex.value;
    ex.innerHTML = '<option value="">Setor…</option>' + comEstacoes.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
    ex.value = comEstacoes.includes(exAtual) ? exAtual : '';
    const sel = root.querySelector('[data-setores]');
    const atual = sel.value;
    sel.innerHTML = '<option value="">Setor…</option>' + d.setores.filter((s) => s.ativo).map((s) => `<option value="${esc(s.valor)}">${esc(s.rotulo)}</option>`).join('');
    sel.value = atual;
    filtrar();
  }

  async function carregar() {
    try {
      const resp = await fetch(root.dataset.api, { credentials: 'same-origin', cache: 'no-store' });
      desenhar(await resp.json());
    } catch (err) { toast('error', err.message); }
  }

  root.addEventListener('change', async (ev) => {
    const c = ev.target.closest('input[data-tipo]');
    if (!c) return;
    const corpo = { tipo: c.dataset.tipo, ativo: c.checked ? 1 : 0 };
    if (c.dataset.tipo === 'estacao') Object.assign(corpo, { estacao: c.dataset.estacao, setor: c.dataset.setor });
    else Object.assign(corpo, { valor: c.dataset.valor, rotulo: c.dataset.rotulo });
    try { desenhar(await enviar(corpo)); toast('success', 'Catálogo atualizado.'); }
    catch (err) { toast('error', err.message); c.checked = !c.checked; }
  });

  async function excluir(corpo, mensagem) {
    const ok = typeof window.confirmDialog === 'function' ? await window.confirmDialog(mensagem) : false;
    if (!ok) return;
    try {
      const resp = await fetch(root.dataset.excluirUrl, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
      const dados = await resp.json().catch(() => ({}));
      if (!resp.ok || !dados.ok) throw new Error(dados.error || 'Não foi possível excluir.');
      desenhar(dados);
      toast('success', `${dados.excluidas} estação(ões) excluída(s).`);
    } catch (err) { toast('error', err.message); }
  }

  root.addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-excluir-estacao]');
    if (b) { excluir({ tipo: 'estacao', estacao: b.dataset.excluirEstacao, setor: b.dataset.setor }, `Excluir a estação ${b.dataset.excluirEstacao} do setor ${b.dataset.setor}? Não dá para desfazer.`); return; }
    if (ev.target.closest('[data-excluir-todas]')) {
      const setor = root.querySelector('[data-excluir-setor]').value;
      if (!setor) { toast('info', 'Escolha o setor.'); return; }
      excluir({ tipo: 'estacao', setor, todas: true }, `Excluir TODAS as estações do setor ${setor}? Não dá para desfazer.`);
    }
  });

  root.addEventListener('submit', async (ev) => {
    const f = ev.target.closest('form[data-novo]');
    if (!f) return;
    ev.preventDefault();
    const corpo = { tipo: f.dataset.novo, ...Object.fromEntries(new FormData(f).entries()) };
    try { desenhar(await enviar(corpo)); f.reset(); toast('success', 'Item adicionado.'); }
    catch (err) { toast('error', err.message); }
  });

  carregar();
})();
