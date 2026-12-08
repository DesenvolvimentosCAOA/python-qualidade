// Configurações › WhatsApp › Conexão: status, QR Code, ações, envio de teste e histórico.
(() => {
  const root = document.getElementById('wa-conexao');
  if (!root) return;
  const { esc, toast, api, dataHora, telefone } = window.QAPPWa;
  const ROTULOS = {
    conectado: ['Conectado', 'badge-success'], qr: ['Aguardando leitura do QR Code', 'badge-warning'],
    conectando: ['Conectando…', 'badge-info'], iniciando: ['Iniciando…', 'badge-info'],
    desconectado: ['Desconectado', 'badge-error'], indisponivel: ['Serviço parado', 'badge-error'],
  };
  const campo = (nome, valor) => { root.querySelector(`[data-campo="${nome}"]`).textContent = valor || '—'; };
  let qrAtual = '';

  function desenharStatus(d) {
    const p = d.ponte || {};
    const [rotulo, classe] = ROTULOS[p.status] || [p.status || '—', 'badge-ghost'];
    const badge = root.querySelector('[data-status-badge]');
    badge.className = `badge badge-sm ${classe}`;
    badge.textContent = rotulo;
    const qr = root.querySelector('[data-qr]');
    if (p.status === 'qr' && p.qr) {
      if (p.qr !== qrAtual) qr.innerHTML = `<img src="${esc(p.qr)}" alt="QR Code para conectar o WhatsApp">`;
      qrAtual = p.qr;
    } else {
      qrAtual = '';
      const icone = p.status === 'conectado' ? 'bi-check-circle-fill text-success' : (p.status === 'indisponivel' ? 'bi-exclamation-octagon text-error' : 'bi-hourglass-split');
      qr.innerHTML = `<div><i class="bi ${icone}" style="font-size:3rem" aria-hidden="true"></i><p class="ust-muted m-0">${esc(rotulo)}</p></div>`;
    }
    campo('numero', telefone(p.numero));
    campo('nome', p.nome);
    campo('fila', p.fila !== undefined ? String(p.fila) : '');
    campo('minuto', p.enviadas_ultimo_minuto !== undefined ? `${p.enviadas_ultimo_minuto} de ${p.max_por_minuto}` : '');
    campo('porta', d.servidor && d.servidor.porta ? `127.0.0.1:${d.servidor.porta}` : 'não iniciado');
    campo('erro', p.ultimoErro || (d.servidor && d.servidor.erro));
  }

  async function atualizarStatus() {
    try { desenharStatus(await api(root.dataset.status)); }
    catch (err) { desenharStatus({ ponte: { status: 'indisponivel', ultimoErro: err.message } }); }
  }

  async function carregarMensagens() {
    const corpo = root.querySelector('[data-mensagens-lista]');
    try {
      const { mensagens } = await api(root.dataset.mensagens);
      corpo.innerHTML = mensagens.length ? mensagens.map((m) => `<tr>
        <td class="whitespace-nowrap">${dataHora(m.criado_em)}</td>
        <td>${m.direcao === 'entrada' ? '<span class="badge badge-xs badge-info">Recebida</span>' : '<span class="badge badge-xs">Enviada</span>'}</td>
        <td class="whitespace-nowrap">${esc(telefone(m.telefone) || m.telefone)}</td><td>${esc(m.nome)}</td>
        <td class="wa-texto">${esc(m.texto)}</td><td>${esc(m.origem)}</td><td>${esc(m.status)}</td></tr>`).join('')
        : '<tr><td colspan="7" class="ust-muted">Nenhuma mensagem registrada.</td></tr>';
    } catch (err) {
      corpo.innerHTML = `<tr><td colspan="7" class="text-error">${esc(err.message)}</td></tr>`;
    }
  }

  root.addEventListener('click', async (ev) => {
    const botao = ev.target.closest('[data-acao]');
    if (botao) {
      const acao = botao.dataset.acao;
      if (acao === 'desconectar') {
        const ok = typeof window.confirmDialog === 'function'
          ? await window.confirmDialog('Desconectar o número do QAPP? Será preciso ler um novo QR Code.') : false;
        if (!ok) return;
      }
      botao.disabled = true;
      try { await api(root.dataset.acao, { acao }); toast('success', acao === 'desconectar' ? 'Número desconectado.' : 'Reconectando…'); }
      catch (err) { toast('error', err.message); }
      finally { botao.disabled = false; setTimeout(atualizarStatus, 1500); }
    }
    if (ev.target.closest('[data-recarregar]')) carregarMensagens();
  });

  root.querySelector('[data-form-teste]').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const form = ev.currentTarget;
    const botao = form.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      await api(root.dataset.teste, { para: form.para.value, texto: form.texto.value });
      toast('success', 'Mensagem colocada na fila de envio.');
      carregarMensagens();
    } catch (err) { toast('error', err.message); }
    finally { botao.disabled = false; }
  });

  atualizarStatus();
  carregarMensagens();
  setInterval(() => { if (!document.hidden) atualizarStatus(); }, 3000);
})();
