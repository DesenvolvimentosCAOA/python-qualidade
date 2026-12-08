// Fluxograma dos Fluxos de Resposta (SVG próprio, sem biblioteca). Só visualização: gerado a partir das etapas.
// QAPPWaFluxograma.desenhar(container, { gatilho: {titulo, subtitulo}, etapas }, destaque|null, aoClicar(etapaId))
//   destaque = { caminho: [ids], respostas: [{etapa, campo, valor}], status }
(() => {
  const NS = 'http://www.w3.org/2000/svg';
  const W = 220, H = 92, GX = 46, GY = 78, MARGEM = 24;
  const TIPOS = {
    gatilho: ['⚡', 'Gatilho'], mensagem: ['💬', 'Informativa'], menu: ['☰', 'Menu'],
    pergunta: ['❓', 'Pergunta'], fim: ['■', 'Fim'],
  };

  function el(nome, attrs, pai) {
    const e = document.createElementNS(NS, nome);
    Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v));
    if (pai) pai.appendChild(e);
    return e;
  }

  function cortar(texto, max) {
    const t = String(texto || '').replace(/\s+/g, ' ').trim();
    return t.length > max ? `${t.slice(0, max - 1)}…` : t;
  }

  function linhas(texto, porLinha, maxLinhas) {
    const palavras = String(texto || '').replace(/\s+/g, ' ').trim().split(' ');
    const saida = [];
    let atual = '';
    for (const p of palavras) {
      if ((`${atual} ${p}`).trim().length > porLinha) { saida.push(atual); atual = p; } else atual = `${atual} ${p}`.trim();
      if (saida.length === maxLinhas) break;
    }
    if (saida.length < maxLinhas && atual) saida.push(atual);
    const total = saida.join(' ').length;
    if (total < String(texto || '').replace(/\s+/g, ' ').trim().length && saida.length) saida[saida.length - 1] = cortar(`${saida[saida.length - 1]}…`, porLinha);
    return saida.slice(0, maxLinhas);
  }

  function montarGrafo(fluxo) {
    const etapas = fluxo.etapas || [];
    const nos = [{ id: 'gatilho', tipo: 'gatilho', titulo: fluxo.gatilho.titulo, texto: fluxo.gatilho.subtitulo }];
    const arestas = [];
    let temFim = false;
    const ids = new Set(etapas.map((e) => e.id));
    etapas.forEach((e) => nos.push({ id: e.id, tipo: e.tipo, titulo: e.id, texto: e.mensagem, campo: e.campo }));
    if (etapas.length) arestas.push({ de: 'gatilho', para: etapas[0].id, rotulo: '' });
    const ligar = (de, para, rotulo) => {
      const alvo = para && ids.has(para) ? para : 'fim';
      if (alvo === 'fim') temFim = true;
      arestas.push({ de, para: alvo, rotulo });
    };
    etapas.forEach((e) => {
      if (e.tipo === 'menu') (e.opcoes || []).forEach((o) => ligar(e.id, o.proxima, cortar(`${o.tecla} ${o.rotulo || ''}`, 22)));
      else ligar(e.id, e.proxima, e.tipo === 'pergunta' ? 'resposta' : '');
    });
    if (temFim) nos.push({ id: 'fim', tipo: 'fim', titulo: 'Fim', texto: 'Conversa encerrada' });
    return { nos, arestas };
  }

  function niveis(grafo) {
    const nivel = { gatilho: 0 };
    const fila = ['gatilho'];
    while (fila.length) {
      const atual = fila.shift();
      grafo.arestas.filter((a) => a.de === atual && a.para !== 'fim').forEach((a) => {
        if (nivel[a.para] === undefined) { nivel[a.para] = nivel[atual] + 1; fila.push(a.para); }
      });
    }
    let max = Math.max(0, ...Object.values(nivel));
    grafo.nos.forEach((n) => { if (n.id !== 'fim' && nivel[n.id] === undefined) nivel[n.id] = ++max; });   // sem caminho até ela
    if (grafo.nos.some((n) => n.id === 'fim')) nivel.fim = max + 1;
    return nivel;
  }

  function desenhar(container, fluxo, destaque, aoClicar) {
    container.innerHTML = '';
    const grafo = montarGrafo(fluxo);
    if (grafo.nos.length < 2) { container.innerHTML = '<p class="ust-muted p-3 m-0">Adicione etapas para ver o fluxograma.</p>'; return; }
    const nivel = niveis(grafo);
    const porNivel = {};
    grafo.nos.forEach((n) => { (porNivel[nivel[n.id]] = porNivel[nivel[n.id]] || []).push(n); });
    const larguraMax = Math.max(...Object.values(porNivel).map((l) => l.length * W + (l.length - 1) * GX));
    const pos = {};
    Object.entries(porNivel).forEach(([nv, lista]) => {
      const largura = lista.length * W + (lista.length - 1) * GX;
      lista.forEach((n, i) => { pos[n.id] = { x: MARGEM + (larguraMax - largura) / 2 + i * (W + GX), y: MARGEM + Number(nv) * (H + GY) }; });
    });
    const niveisTotal = Math.max(...Object.values(nivel)) + 1;
    const largura = larguraMax + MARGEM * 2 + 90;
    const altura = niveisTotal * (H + GY) - GY + MARGEM * 2;
    const svg = el('svg', { viewBox: `0 0 ${largura} ${altura}`, width: largura, height: altura, class: 'wa-fg', role: 'img', 'aria-label': 'Fluxograma do fluxo' }, container);
    const defs = el('defs', {}, svg);
    ['', '-on'].forEach((suf) => {
      const m = el('marker', { id: `wa-seta${suf}`, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto-start-reverse' }, defs);
      el('path', { d: 'M0,0 L10,5 L0,10 z', class: `wa-fg-seta${suf}` }, m);
    });

    const caminho = destaque ? ['gatilho', ...(destaque.caminho || [])] : [];
    if (destaque && destaque.status === 'concluida' && caminho.length > 1) caminho.push('fim');
    const percorrida = (a) => caminho.some((id, i) => id === a.de && caminho[i + 1] === a.para);
    const respostasPorEtapa = {};
    ((destaque && destaque.respostas) || []).forEach((r) => { respostasPorEtapa[r.etapa] = r.valor; });

    grafo.arestas.forEach((a) => {
      const s = pos[a.de], t = pos[a.para];
      if (!s || !t) return;
      const on = percorrida(a);
      let d, lx, ly;
      if (nivel[a.para] > nivel[a.de]) {
        const x1 = s.x + W / 2, y1 = s.y + H, x2 = t.x + W / 2, y2 = t.y;
        d = `M${x1},${y1} C${x1},${y1 + GY / 2} ${x2},${y2 - GY / 2} ${x2},${y2 - 2}`;
        lx = (x1 + x2) / 2; ly = (y1 + y2) / 2;
      } else {                                           // volta ou mesmo nível: contorna pela direita
        const x1 = s.x + W, y1 = s.y + H / 2, x2 = t.x + W, y2 = t.y + H / 2;
        const curva = 70 + Math.abs(nivel[a.de] - nivel[a.para]) * 12;
        d = `M${x1},${y1} C${x1 + curva},${y1} ${x2 + curva},${y2} ${x2 + 2},${y2}`;
        lx = Math.max(x1, x2) + curva * 0.75; ly = (y1 + y2) / 2;
      }
      el('path', { d, class: `wa-fg-aresta${on ? ' is-on' : ''}`, 'marker-end': `url(#wa-seta${on ? '-on' : ''})` }, svg);
      if (a.rotulo) {
        const g = el('g', { class: `wa-fg-rotulo${on ? ' is-on' : ''}` }, svg);
        const largRot = Math.min(a.rotulo.length * 6.4 + 12, 150);
        el('rect', { x: lx - largRot / 2, y: ly - 10, width: largRot, height: 18, rx: 9 }, g);
        el('text', { x: lx, y: ly + 3, 'text-anchor': 'middle' }, g).textContent = a.rotulo;
      }
    });

    grafo.nos.forEach((n) => {
      const p = pos[n.id];
      const atual = destaque && destaque.status === 'em_andamento' && caminho[caminho.length - 1] === n.id;
      const classes = ['wa-fg-no', `is-${n.tipo}`];
      if (caminho.includes(n.id)) classes.push('is-percorrido');
      if (atual) classes.push('is-atual');
      const g = el('g', { class: classes.join(' '), transform: `translate(${p.x},${p.y})`, tabindex: n.tipo === 'gatilho' || n.tipo === 'fim' ? -1 : 0 }, svg);
      el('rect', { width: W, height: H, rx: 10 }, g);
      const [icone, rotulo] = TIPOS[n.tipo] || ['', n.tipo];
      el('text', { x: 10, y: 18, class: 'wa-fg-tipo' }, g).textContent = `${icone} ${rotulo}${n.tipo === 'gatilho' || n.tipo === 'fim' ? '' : ` · ${cortar(n.titulo, 18)}`}`;
      if (n.tipo === 'gatilho') el('text', { x: 10, y: 38, class: 'wa-fg-titulo' }, g).textContent = cortar(n.titulo, 30);
      const corpo = n.tipo === 'gatilho' ? linhas(n.texto, 34, 2) : linhas(n.texto, 34, n.campo ? 2 : 3);
      corpo.forEach((l, i) => { el('text', { x: 10, y: (n.tipo === 'gatilho' ? 56 : 38) + i * 15, class: 'wa-fg-texto' }, g).textContent = l; });
      if (n.campo && n.tipo !== 'gatilho') el('text', { x: 10, y: H - 8, class: 'wa-fg-campo' }, g).textContent = `grava em {${n.campo}}`;
      if (respostasPorEtapa[n.id] !== undefined) {
        const r = el('g', { class: 'wa-fg-resposta', transform: `translate(0,${H + 4})` }, g);
        el('rect', { width: W, height: 20, rx: 6 }, r);
        el('text', { x: 8, y: 14 }, r).textContent = `↳ ${cortar(respostasPorEtapa[n.id], 36)}`;
      }
      el('title', {}, g).textContent = `${rotulo}: ${n.texto || ''}${respostasPorEtapa[n.id] !== undefined ? `\nResposta: ${respostasPorEtapa[n.id]}` : ''}`;
      if (aoClicar && n.tipo !== 'gatilho' && n.tipo !== 'fim') {
        g.style.cursor = 'pointer';
        g.addEventListener('click', () => aoClicar(n.id));
        g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); aoClicar(n.id); } });
      }
    });
  }

  window.QAPPWaFluxograma = { desenhar };
})();
