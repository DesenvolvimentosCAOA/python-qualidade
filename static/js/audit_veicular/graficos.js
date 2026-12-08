/* Auditoria: gráficos em SVG (linha, barras, Pareto), leves e sem biblioteca externa. window.AUDG */
(function () {
  'use strict';
  const { esc } = window.AUD;
  const PALETA = ['#2f4858', '#c25e00', '#1a7f4b', '#0f7c8c', '#b3261e', '#8a6d00', '#5b6778'];
  const OK = '#1a7f4b', NOK = '#b3261e', META = '#c28a00';
  const num = (v, d = 1) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: d }));
  const pct = (v, d = 1) => (v == null ? 'sem dado' : `${(v * 100).toLocaleString('pt-BR', { maximumFractionDigits: d })}%`);
  const escala = (min, max, a, b) => { const d = max - min || 1; return (v) => a + ((v - min) / d) * (b - a); };
  const passo = (alvo) => { const p = 10 ** Math.floor(Math.log10(alvo || 1)); const n = alvo / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p; };
  const vazio = '<p class="aud-vazio">Sem dados no período.</p>';

  /** series=[{nome, cor, valores[]}], rotulos[], opções {meta, pct, min, max, alt} */
  function linha(series, rotulos, o = {}) {
    const W = 640, H = o.alt || 230, L = 44, R = 22, T = 14, B = 28;
    const vals = series.flatMap((s) => s.valores).filter((v) => v != null);
    if (!vals.length) return vazio;
    let mn = o.min ?? Math.min(...vals, o.meta ?? Infinity), mx = o.max ?? Math.max(...vals, o.meta ?? -Infinity);
    if (o.pct) { mn = o.min ?? 0; mx = o.max ?? 1; }
    if (mn === mx) { mn = Math.min(0, mn); mx = mx > 0 ? mx * 1.2 : 1; }
    const x = (i) => L + (rotulos.length === 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (rotulos.length - 1)), y = escala(mn, mx, H - B, T);
    const st = passo((mx - mn) / 5) || 1, fmt = (v) => (o.pct ? `${Math.round(v * 100)}%` : num(v, 1));
    let s = `<svg class="aud-graf" viewBox="0 0 ${W} ${H}" role="img">`;
    for (let t = Math.ceil(mn / st) * st; t <= mx + 1e-9; t += st) s += `<line class="grade" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text class="eixo" x="${L - 6}" y="${y(t) + 3}" text-anchor="end">${fmt(t)}</text>`;
    const salto = Math.ceil(rotulos.length / 12);
    rotulos.forEach((r, i) => { if (i % salto === 0) s += `<text class="eixo" x="${x(i)}" y="${H - 9}" text-anchor="middle">${esc(r)}</text>`; });
    if (o.meta != null) s += `<line class="meta" x1="${L}" x2="${W - R}" y1="${y(o.meta)}" y2="${y(o.meta)}"/><text x="${W - R}" y="${y(o.meta) - 4}" text-anchor="end" fill="${META}">meta ${fmt(o.meta)}</text>`;
    series.forEach((se, k) => {
      const cor = se.cor || PALETA[k % PALETA.length];
      const pts = se.valores.map((v, i) => (v == null ? null : [x(i), y(v), v]));
      let d = '';
      pts.forEach((p, i) => { if (p) d += `${pts[i - 1] ? 'L' : 'M'}${p[0]},${p[1]} `; });
      s += `<path d="${d}" fill="none" stroke="${cor}" stroke-width="2"/>` + pts.filter(Boolean).map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="3" fill="${cor}"><title>${esc(se.nome)}: ${fmt(p[2])}</title></circle>`).join('');
    });
    s += '</svg>';
    if (series.length > 1) s += `<div class="text-xs flex gap-3 mt-1">${series.map((se, k) => `<span><i style="display:inline-block;width:10px;height:3px;background:${se.cor || PALETA[k % PALETA.length]};margin-right:4px"></i>${esc(se.nome)}</span>`).join('')}</div>`;
    return s;
  }

  /** itens=[{rotulo, valor, cor, extra}], opções {max, meta, pct, fmt} */
  function barras(itens, o = {}) {
    if (!itens.length) return vazio;
    const mx = o.max ?? Math.max(...itens.map((i) => i.valor || 0), 1), fmt = o.fmt || ((v) => (o.pct ? pct(v) : num(v, 1)));
    return `<div>${itens.map((i) => `<div class="aud-barra"><span title="${esc(i.rotulo)}">${esc(i.rotulo)}</span>
      <span class="aud-barra-fundo"><span style="width:${Math.min(100, ((i.valor || 0) / mx) * 100)}%;background:${i.cor || PALETA[0]}"></span></span><span>${fmt(i.valor)}${esc(i.extra || '')}</span></div>`).join('')}</div>`;
  }

  /** Pareto: barras ordenadas e a linha do acumulado. itens=[{rotulo, valor}] */
  function pareto(itens, o = {}) {
    if (!itens.length) return vazio;
    const W = 640, H = 260, L = 44, R = 40, T = 14, B = 70, total = itens.reduce((a, i) => a + i.valor, 0) || 1;
    const mx = Math.max(...itens.map((i) => i.valor)), y = escala(0, mx, H - B, T), y2 = escala(0, 1, H - B, T), larg = (W - L - R) / itens.length;
    let ac = 0, linha2 = '';
    let s = `<svg class="aud-graf" viewBox="0 0 ${W} ${H}" role="img"><line class="grade" x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}"/>`;
    itens.forEach((i, k) => {
      ac += i.valor;
      const cx = L + larg * k + larg / 2;
      s += `<rect x="${cx - larg * 0.35}" y="${y(i.valor)}" width="${larg * 0.7}" height="${y(0) - y(i.valor)}" fill="${PALETA[0]}"><title>${esc(i.rotulo)}: ${num(i.valor, 0)}</title></rect>`;
      s += `<text class="eixo" transform="translate(${cx},${H - B + 10}) rotate(35)" text-anchor="start">${esc(i.rotulo.slice(0, 18))}</text>`;
      linha2 += `${k ? 'L' : 'M'}${cx},${y2(ac / total)} `;
    });
    s += `<path d="${linha2}" fill="none" stroke="${PALETA[1]}" stroke-width="2"/><text class="eixo" x="${W - R + 4}" y="${y2(1) + 3}">100%</text><text class="eixo" x="${L - 6}" y="${y(mx) + 3}" text-anchor="end">${num(mx, 0)}</text></svg>`;
    return s;
  }

  window.AUDG = { linha, barras, pareto, num, pct, OK, NOK, META, PALETA };
}());
