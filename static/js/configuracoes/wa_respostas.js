// Configurações › WhatsApp › Respostas Automáticas: liga/desliga, fluxo padrão, mensagem padrão e público.
(() => {
  const root = document.getElementById('wa-respostas');
  if (!root) return;
  const { esc, toast, api, telefone, semAcento } = window.QAPPWa;
  const form = root.querySelector('[data-form]');
  const lista = root.querySelector('[data-usuarios]');
  const busca = root.querySelector('[data-busca]');

  function desenhar(d) {
    const c = d.config;
    form.auto_ativo.checked = c.auto_ativo === '1';
    form.msg_fallback.value = c.msg_fallback;
    form.sessao_minutos.value = c.sessao_minutos;
    form.querySelectorAll('[name="publico"]').forEach((r) => { r.checked = r.value === c.publico; });
    form.fluxo_padrao.innerHTML = '<option value="">Nenhum</option>' + d.fluxos.map((f) => `<option value="${f.id}">${esc(f.nome)}${f.ativo ? '' : ' (inativo)'}</option>`).join('');
    form.fluxo_padrao.value = c.fluxo_padrao;
    const marcados = new Set(String(c.publico_matriculas || '').split(',').filter(Boolean).map(Number));
    const comNumero = d.contatos.filter((u) => u.telefone);
    root.querySelector('[data-contagem]').textContent = `${comNumero.length} com número`;
    lista.innerHTML = comNumero.length ? comNumero.map((u) => `<label data-texto="${esc(semAcento(`${u.nome} ${u.matricula} ${u.setor}`))}">
      <input type="checkbox" class="checkbox checkbox-xs" value="${u.matricula}" ${marcados.has(u.matricula) ? 'checked' : ''}>
      <span class="grow"><b>${esc(u.nome)}</b> <span class="ust-muted">${String(u.matricula).padStart(7, '0')} · ${esc(u.setor)}</span></span>
      ${u.admin ? '<span class="badge badge-xs">Admin</span>' : ''}<span class="ust-muted">${esc(telefone(u.telefone))}</span></label>`).join('')
      : '<p class="ust-muted p-2 m-0">Nenhum usuário com número cadastrado.</p>';
    filtrar();
  }

  function filtrar() {
    const termo = semAcento(busca.value.trim());
    lista.querySelectorAll('label[data-texto]').forEach((l) => { l.hidden = !l.dataset.texto.includes(termo); });
  }
  busca.addEventListener('input', filtrar);

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const botao = form.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      const publico = (form.querySelector('[name="publico"]:checked') || {}).value || 'todos';
      const matriculas = [...lista.querySelectorAll('input:checked')].map((i) => i.value).join(',');
      desenhar(await api(root.dataset.api, {
        auto_ativo: form.auto_ativo.checked ? '1' : '0', fluxo_padrao: form.fluxo_padrao.value, msg_fallback: form.msg_fallback.value,
        sessao_minutos: form.sessao_minutos.value, publico, publico_matriculas: matriculas,
      }));
      toast('success', 'Configurações salvas.');
    } catch (err) { toast('error', err.message); }
    finally { botao.disabled = false; }
  });

  api(root.dataset.api).then(desenhar).catch((err) => toast('error', err.message));
})();
