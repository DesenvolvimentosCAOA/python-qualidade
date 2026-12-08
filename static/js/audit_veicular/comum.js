/* Auditoria: utilitários compartilhados das telas (window.AUD). */
(function () {
  'use strict';
  const esc = window.QAPP.esc;
  const toast = (kind, msg) => (window.showToast ? window.showToast(kind, msg) : console.log(kind, msg));
  const fmtDate = (iso) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '—');
  const fmtDateTime = (iso) => (iso && iso.length >= 16 ? `${fmtDate(iso)} ${iso.slice(11, 16)}` : fmtDate(iso));

  async function api(url, options) {
    const opts = { credentials: 'same-origin', ...options };
    opts.headers = { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json', ...(opts.headers || {}) };
    if (opts.body && !(opts.body instanceof FormData)) opts.headers['Content-Type'] = 'application/json';
    const res = await fetch(url, opts);
    let json = {};
    try { json = await res.json(); } catch (_e) { /* sem corpo JSON */ }
    if (!res.ok || json.ok === false) throw new Error(json.error || `Erro ${res.status}`);
    return json;
  }

  const kpi = (label, value, tone, icon) => `<article class="qk" data-tone="${esc(tone || 'primary')}">
    <span class="qk-label"><i class="bi ${icon}" aria-hidden="true"></i>${esc(label)}</span><strong class="qk-value">${esc(value)}</strong></article>`;

  // Foto do carro por modelo e cor (static/img/audit/frota/MODELO_COR.webp); sem foto, mostra o ícone.
  const fotoVeiculo = (base, modelo, cor) => `<img src="${base}/${encodeURIComponent(modelo)}_${encodeURIComponent(cor || '')}.webp" alt="" loading="lazy"
    onerror="this.replaceWith(Object.assign(document.createElement('i'),{className:'bi bi-car-front-fill'}))">`;

  // Converte a foto escolhida para WEBP (até 1600 px) antes de enviar; o servidor só aceita WEBP nos defeitos.
  async function paraWebp(file, maxLado = 1600) {
    if (file.type === 'image/webp' && file.size < 1.5 * 1048576) return file;
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, maxLado / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bmp.width * k); canvas.height = Math.round(bmp.height * k);
    canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((ok) => canvas.toBlob(ok, 'image/webp', 0.82));
    if (!blob || blob.type !== 'image/webp') throw new Error('Este navegador não converte para WEBP.');
    return new File([blob], 'foto.webp', { type: 'image/webp' });
  }

  // ---------------------------------------------------------------- tradução do texto digitado
  // Elementos com data-livre guardam o que as pessoas digitam. A tela mostra, embaixo, a tradução automática para o idioma escolhido
  // (feita no servidor, sem enviar nada para fora); o original nunca muda. Elementos hidden só mostram a tradução (campos de formulário).
  const NOMES_IDIOMA = { pt: 'Português', en: 'English', zh: '中文' };
  const idioma = () => { const v = localStorage.getItem('aud:idioma'); return NOMES_IDIOMA[v] ? v : 'pt'; };
  const memoria = new Map();
  async function traduzirLivres(raiz) {
    const url = raiz.dataset.traduzirUrl, lang = idioma();
    if (!url) return;
    const alvos = [...raiz.querySelectorAll('[data-livre]')].filter((e) => e.dataset.traduzido !== lang);
    const textos = [...new Set(alvos.map((e) => e.textContent.trim()).filter(Boolean))].filter((t) => !memoria.has(`${lang}|${t}`));
    for (let i = 0; i < textos.length; i += 40) {
      const lote = textos.slice(i, i + 40);
      try { (await api(url, { method: 'POST', body: JSON.stringify({ idioma: lang, textos: lote }) })).itens.forEach((r, k) => memoria.set(`${lang}|${lote[k]}`, r)); }
      catch (_e) { return; }
    }
    alvos.forEach((e) => {
      e.dataset.traduzido = lang;
      if (e.nextElementSibling && e.nextElementSibling.classList.contains('aud-trad')) e.nextElementSibling.remove();
      const t = memoria.get(`${lang}|${e.textContent.trim()}`);
      if (!t) return;
      const no = document.createElement('div');
      no.className = 'aud-trad'; no.setAttribute('translate', 'no');
      no.innerHTML = `<small>${esc(e.dataset.rotulo ? e.dataset.rotulo + ' · ' : '')}tradução automática (aproximada)</small><p>${esc(t)}</p>`;
      e.after(no);
    });
  }
  /** Liga o seletor de idioma (a troca recarrega a página, que monta as telas de novo; ver i18n.js) e, se a tradução automática
   *  estiver instalada, traduz os textos digitados sempre que a tela redesenha. */
  async function iniciarIdioma(raiz) {
    const seletor = document.querySelector('[data-aud-idioma]');
    if (seletor) {
      seletor.hidden = false; seletor.value = idioma();
      seletor.addEventListener('change', () => { try { localStorage.setItem('aud:idioma', seletor.value); } catch (_e) { /* sem armazenamento */ } location.reload(); });
    }
    if (!raiz || !raiz.dataset.traduzirStatus) return;
    let ligado = false;
    try { ligado = (await api(raiz.dataset.traduzirStatus)).disponivel; } catch (_e) { ligado = false; }
    if (!ligado) return;
    let timer;
    new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(() => traduzirLivres(raiz), 300); }).observe(raiz, { childList: true, subtree: true });
    traduzirLivres(raiz);
  }

  window.AUD = { esc, toast, fmtDate, fmtDateTime, api, kpi, fotoVeiculo, paraWebp, iniciarIdioma, traduzirLivres };
}());
