/* Auditoria: telas em português, inglês e chinês. As telas são escritas em português; aqui o texto é trocado depois de montado, usando
   o dicionário de idiomas.js (AUD_DICIONARIO). Só o que aparece muda; o que se grava no banco continua em português. Texto digitado pelas
   pessoas fica como foi escrito (data-livre; a tradução automática dele é feita à parte). A página recarrega ao trocar de idioma.
   Só a área de conteúdo (<main>) é traduzida; o menu e a barra do QAPP seguem em português. window.AUD_TR(texto) traduz um texto avulso. */
(function () {
  'use strict';
  const IDIOMA = (() => { try { const i = localStorage.getItem('aud:idioma'); return ['pt', 'en', 'zh'].includes(i) ? i : 'pt'; } catch (e) { return 'pt'; } })();
  window.AUD_IDIOMA = IDIOMA;
  window.AUD_TR = (t) => t;
  document.documentElement.setAttribute('data-aud-idioma-atual', IDIOMA);
  if (IDIOMA === 'pt' || !window.AUD_DICIONARIO) return;

  const col = IDIOMA === 'en' ? 1 : 2, exatas = new Map(), padroes = [];
  const escapar = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  for (const linha of window.AUD_DICIONARIO.split('\n')) {
    const p = linha.split('|');
    if (p.length !== 3) continue;
    const chave = p[0], valor = p[col];
    if (!/\{n?\}/.test(chave)) { exatas.set(chave, valor); continue; }
    // {} casa com qualquer texto; {n} só com número
    const partes = chave.split(/(\{n?\})/);
    const re = partes.map((x, i) => (i % 2 ? (x === '{n}' ? '([0-9.,]+)' : '(.*?)') : escapar(x))).join('');
    padroes.push({ re: new RegExp('^' + re + '$'), valor, peso: partes.filter((x, i) => !(i % 2)).join('').trim().length });
  }
  padroes.sort((a, b) => b.peso - a.peso);   // o padrão mais específico vence

  const SEPARADORES = [' | ', ' · ', ': ', ' - ', ', '];
  const temLetra = (s) => /[A-Za-zÀ-ÿ]/.test(s);

  function traduzir(s, nivel) {
    if (!temLetra(s)) return s;
    if (exatas.has(s)) return exatas.get(s);
    for (const { re, valor } of padroes) {
      const m = re.exec(s);
      if (!m) continue;
      let i = 0;
      return valor.replace(/\{(\d*)\}/g, (_, n) => { const g = m[n ? Number(n) : ++i] ?? ''; return nivel < 3 ? traduzir(g, nivel + 1) : g; });
    }
    if (nivel > 2) return s;
    for (const sep of SEPARADORES) {
      if (!s.includes(sep)) continue;
      const partes = s.split(sep), novas = partes.map((x) => traduzir(x, nivel + 1));
      if (novas.some((x, i) => x !== partes[i])) return novas.join(IDIOMA === 'zh' && sep === ': ' ? '：' : sep);
    }
    // "Responsável *", "Peça:" e parecidos: traduz o miolo e mantém a pontuação
    const m = /^([(*•—\s]*)(.*?)([\s:*)?.!…]*)$/s.exec(s);
    if (m && (m[1] || m[3]) && exatas.has(m[2])) return m[1] + exatas.get(m[2]) + m[3];
    // minúscula no meio da frase (ex.: "peça" em "Pareto de defeitos por peça"): tenta a forma com inicial maiúscula
    const cap = s.charAt(0).toUpperCase() + s.slice(1);
    if (cap !== s && exatas.has(cap)) return exatas.get(cap).toLowerCase();
    return s;
  }

  const tr = (texto) => {
    if (typeof texto !== 'string') return texto;
    const [, antes, miolo, depois] = /^(\s*)(.*?)(\s*)$/s.exec(texto);
    if (!miolo) return texto;
    const limpo = miolo.replace(/\s+/g, ' '), novo = traduzir(limpo, 0);
    return novo === limpo ? texto : antes + novo + depois;
  };
  window.AUD_TR = tr;

  const ATRIBUTOS = ['placeholder', 'title', 'aria-label', 'alt'];
  const feito = new WeakMap();   // o que já foi escrito em cada nó, para não traduzir a tradução
  const PULAR = 'script, style, textarea, [translate="no"], [data-livre], .aud-trad, svg';

  function noTexto(n) {
    if (feito.get(n) === n.nodeValue || !n.parentElement || n.parentElement.closest(PULAR)) return;
    const pai = n.parentElement;
    if (pai.tagName === 'OPTION' && !pai.hasAttribute('value')) pai.setAttribute('value', pai.textContent);   // o valor continua em português
    const novo = tr(n.nodeValue);
    feito.set(n, novo);
    if (novo !== n.nodeValue) n.nodeValue = novo;
  }
  function atributos(el) {
    if (el.closest('[translate="no"]')) return;
    for (const a of ATRIBUTOS) {
      const v = el.getAttribute(a);
      if (!v) continue;
      const marcas = feito.get(el) || {};
      if (marcas[a] === v) continue;
      marcas[a] = tr(v); feito.set(el, marcas);
      if (marcas[a] !== v) el.setAttribute(a, marcas[a]);
    }
  }
  function percorrer(no) {
    if (no.nodeType === Node.TEXT_NODE) return noTexto(no);
    if (no.nodeType !== Node.ELEMENT_NODE) return;
    atributos(no);
    const w = document.createTreeWalker(no, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let n = w.nextNode(); n; n = w.nextNode()) (n.nodeType === Node.TEXT_NODE ? noTexto(n) : atributos(n));
  }

  const iniciar = () => {
    const area = document.querySelector('main') || document.body;
    // o observador roda antes de o navegador desenhar: o português não chega a aparecer
    new MutationObserver((lista) => {
      for (const m of lista) {
        if (m.type === 'childList') m.addedNodes.forEach(percorrer);
        else if (m.type === 'characterData') noTexto(m.target);
        else atributos(m.target);
      }
    }).observe(area, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATRIBUTOS });
    document.documentElement.lang = IDIOMA === 'en' ? 'en' : 'zh-CN';
    percorrer(area);
    // mensagens e confirmações do QAPP que esta tela dispara
    if (window.showToast && !window.showToast._aud) { const f = window.showToast; window.showToast = (k, m, ...r) => f(k, tr(m), ...r); window.showToast._aud = true; }
    if (window.confirmDialog && !window.confirmDialog._aud) { const f = window.confirmDialog; window.confirmDialog = (m, ...r) => f(tr(m), ...r); window.confirmDialog._aud = true; }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
}());
