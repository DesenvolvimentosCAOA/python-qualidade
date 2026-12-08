// Configurações › WhatsApp › Notificações e Contatos: destinatários de cada evento e telefones dos usuários.
(() => {
  const root = document.getElementById('wa-notificacoes');
  if (!root) return;
  const { esc, toast, api, telefone, semAcento } = window.QAPPWa;
  const modal = root.querySelector('[data-modal]');
  let estado = { notificacoes: [], contatos: [] };
  let editando = null;

  function desenharNotificacoes() {
    const corpo = root.querySelector('[data-notificacoes]');
    const comNumero = estado.contatos.filter((c) => c.telefone).length;
    if (!estado.notificacoes.length) {
      corpo.innerHTML = '<tr><td colspan="5" class="ust-muted">Nenhum evento de notificação cadastrado ainda. Os eventos são criados no código (app/services/whatsapp/eventos.py) — veja docs/whatsapp.md.</td></tr>';
      return;
    }
    corpo.innerHTML = estado.notificacoes.map((n) => `<tr data-chave="${esc(n.chave)}">
      <td><input type="checkbox" class="toggle toggle-sm toggle-success" data-campo="ativo" ${n.ativo ? 'checked' : ''} aria-label="Ativar ${esc(n.nome)}"></td>
      <td><b>${esc(n.nome)}</b><div class="ust-user-id">${esc(n.chave)}</div></td><td>${esc(n.descricao)}</td>
      <td><select class="select select-bordered select-xs" data-campo="destino" aria-label="Destinatários de ${esc(n.nome)}">
        <option value="todos" ${n.destino === 'todos' ? 'selected' : ''}>Todos com número (${comNumero})</option>
        <option value="usuarios" ${n.destino === 'usuarios' ? 'selected' : ''}>Usuários específicos</option></select></td>
      <td><button type="button" class="btn btn-ghost btn-xs" data-usuarios ${n.destino === 'usuarios' ? '' : 'disabled'}>
        <i class="bi bi-people" aria-hidden="true"></i> ${n.matriculas.length} selecionado(s)</button></td></tr>`).join('');
  }

  function desenharContatos() {
    const corpo = root.querySelector('[data-contatos]');
    corpo.innerHTML = estado.contatos.length ? estado.contatos.map((c) => `<tr data-matricula="${c.matricula}" data-texto="${esc(semAcento(`${c.nome} ${c.matricula} ${c.setor} ${c.cargo}`))}">
      <td class="ust-user-id">${String(c.matricula).padStart(7, '0')}</td>
      <td><b>${esc(c.nome)}</b> ${c.admin ? '<span class="badge badge-xs">Admin</span>' : ''}</td><td>${esc(c.setor)}</td><td>${esc(c.cargo)}</td>
      <td><input class="input input-bordered input-xs w-48" data-telefone value="${esc(telefone(c.telefone))}" placeholder="55 11 91234-5678" maxlength="25" aria-label="WhatsApp de ${esc(c.nome)}"></td>
      <td><button type="button" class="btn btn-ghost btn-xs" data-salvar-telefone title="Salvar telefone" aria-label="Salvar telefone de ${esc(c.nome)}"><i class="bi bi-floppy" aria-hidden="true"></i></button></td></tr>`).join('')
      : '<tr><td colspan="6" class="ust-muted">Nenhum usuário.</td></tr>';
    filtrar();
  }

  function filtrar() {
    const termo = semAcento(root.querySelector('[data-busca]').value.trim());
    root.querySelectorAll('[data-contatos] tr[data-texto]').forEach((tr) => { tr.hidden = !tr.dataset.texto.includes(termo); });
  }

  async function carregar() {
    try { estado = await api(root.dataset.api); desenharNotificacoes(); desenharContatos(); }
    catch (err) { toast('error', err.message); }
  }

  async function salvarNotificacao(n) {
    try { estado = await api(root.dataset.api, n); desenharNotificacoes(); toast('success', 'Notificação atualizada.'); }
    catch (err) { toast('error', err.message); desenharNotificacoes(); }
  }

  root.querySelector('[data-notificacoes]').addEventListener('change', (ev) => {
    const tr = ev.target.closest('tr[data-chave]');
    const n = { ...estado.notificacoes.find((x) => x.chave === tr.dataset.chave) };
    if (ev.target.dataset.campo === 'ativo') n.ativo = ev.target.checked;
    if (ev.target.dataset.campo === 'destino') n.destino = ev.target.value;
    salvarNotificacao(n);
  });

  root.addEventListener('click', async (ev) => {
    const botao = ev.target.closest('button');
    if (!botao) return;
    if (botao.hasAttribute('data-usuarios')) {
      editando = { ...estado.notificacoes.find((x) => x.chave === botao.closest('tr').dataset.chave) };
      const marcados = new Set(editando.matriculas);
      root.querySelector('#wa-modal-titulo').textContent = `Usuários: ${editando.nome}`;
      const comNumero = estado.contatos.filter((c) => c.telefone);
      root.querySelector('[data-modal-lista]').innerHTML = comNumero.length ? comNumero.map((c) => `<label data-texto="${esc(semAcento(`${c.nome} ${c.matricula} ${c.setor}`))}">
        <input type="checkbox" class="checkbox checkbox-xs" value="${c.matricula}" ${marcados.has(c.matricula) ? 'checked' : ''}>
        <span class="grow"><b>${esc(c.nome)}</b> <span class="ust-muted">${esc(c.setor)}</span></span><span class="ust-muted">${esc(telefone(c.telefone))}</span></label>`).join('')
        : '<p class="ust-muted p-2 m-0">Nenhum usuário com número cadastrado.</p>';
      root.querySelector('[data-modal-busca]').value = '';
      modal.showModal();
    } else if (botao.hasAttribute('data-modal-fechar')) {
      modal.close();
    } else if (botao.hasAttribute('data-modal-salvar')) {
      editando.matriculas = [...root.querySelectorAll('[data-modal-lista] input:checked')].map((i) => Number(i.value));
      modal.close();
      await salvarNotificacao(editando);
    } else if (botao.hasAttribute('data-salvar-telefone')) {
      const tr = botao.closest('tr');
      botao.disabled = true;
      try {
        const resp = await api(root.dataset.telefone, { matricula: tr.dataset.matricula, telefone: tr.querySelector('[data-telefone]').value });
        const contato = estado.contatos.find((c) => String(c.matricula) === tr.dataset.matricula);
        contato.telefone = resp.telefone;
        tr.querySelector('[data-telefone]').value = telefone(resp.telefone);
        desenharNotificacoes();
        toast('success', resp.telefone ? 'Telefone salvo.' : 'Telefone removido.');
      } catch (err) { toast('error', err.message); }
      finally { botao.disabled = false; }
    }
  });

  root.querySelector('[data-contatos]').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && ev.target.matches('[data-telefone]')) { ev.preventDefault(); ev.target.closest('tr').querySelector('[data-salvar-telefone]').click(); }
  });
  root.querySelector('[data-busca]').addEventListener('input', filtrar);
  root.querySelector('[data-modal-busca]').addEventListener('input', (ev) => {
    const termo = semAcento(ev.target.value.trim());
    root.querySelectorAll('[data-modal-lista] label[data-texto]').forEach((l) => { l.hidden = !l.dataset.texto.includes(termo); });
  });

  carregar();
})();
