/* Home do Banco de Dados: monitor QAPP. Somente navegação e relógio; nenhum dado é gravado. */
(function () {
  'use strict';
  const root = document.getElementById('dbm-root');
  if (!root) return;

  const NS = 'http://www.w3.org/2000/svg';
  const data = JSON.parse(document.getElementById('dbm-data').textContent || '{}');
  const sections = (data.sections || []).filter(s => (s.items || []).length);
  const pages = sections.flatMap(s => s.items.map(i => ({ section: s.title, text: i.text, url: i.url })));
  const userName = (data.user || '').toUpperCase();

  const monitor = document.getElementById('dbm-monitor');
  const svg = document.getElementById('dbm-svg');
  const scenes = {
    modules: document.getElementById('dbm-scene-modules'),
    panel: document.getElementById('dbm-scene-panel'),
    sections: document.getElementById('dbm-scene-sections'),
  };
  const readout = document.getElementById('dbm-readout');
  const toast = document.getElementById('dbm-toast');
  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const SETTINGS_KEY = 'qapp.dbm.settings';
  const settings = { crt: true, sweep: !reduceMotion, glitch: !reduceMotion, hex: !reduceMotion };
  try { Object.assign(settings, JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}')); } catch (e) { /* sem storage */ }
  const saveSettings = () => { try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch (e) { /* sem storage */ } };

  let mode = 'modules';
  let paused = false;
  let toastTimer = 0;
  let glitchTimer = 0;

  const red = '#fb1b13', amber = '#ffb03c';
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const rect = (x, y, w, h, fill, more = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" ${more}/>`;
  const line = (x1, y1, x2, y2, color = red, w = 2, more = '') => `<path d="M${x1} ${y1}L${x2} ${y2}" stroke="${color}" stroke-width="${w}" ${more}/>`;
  const text = (x, y, content, size = 20, fill = red, extra = '') => `<text x="${x}" y="${y}" font-size="${size}" fill="${fill}" ${extra}>${content}</text>`;
  const polygon = (pts, fill, stroke = red, sw = 3, more = '') => `<polygon points="${pts}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}" ${more}/>`;
  function hex(x, y, rx, ry, fill, stroke = red, width = 3, more = '') {
    const pts = [[x - rx * .53, y - ry], [x + rx * .53, y - ry], [x + rx, y], [x + rx * .53, y + ry], [x - rx * .53, y + ry], [x - rx, y]].map(p => p.join(',')).join(' ');
    return polygon(pts, fill, stroke, width, more);
  }
  const pad2 = v => String(v).padStart(2, '0');
  // Quebra o rótulo em até duas linhas, preferindo o espaço mais próximo do meio.
  function splitLabel(label) {
    const clean = String(label).replace(/_/g, ' ').trim();
    if (clean.length <= 11 || !clean.includes(' ')) return [clean, ''];
    const mid = clean.length / 2;
    let best = -1;
    for (let i = 0; i < clean.length; i++) if (clean[i] === ' ' && (best < 0 || Math.abs(i - mid) < Math.abs(best - mid))) best = i;
    return [clean.slice(0, best), clean.slice(best + 1)];
  }
  const fitSize = (label, base, max) => Math.max(10, Math.min(base, Math.floor(max / (Math.max(label.length, 1) * .5))));

  function badge(x, y, top, mid, bottom) {
    return `<g>${hex(x, y, 88, 79, '#260000', red, 5)}${hex(x, y, 79, 69, '#410303', '#8f0908', 2)}
      ${text(x, y - 30, top, 16, red, 'text-anchor="middle" class="condensed"')}
      ${text(x, y + 10, mid, 52, red, 'text-anchor="middle" class="condensed"')}
      ${text(x, y + 48, bottom, 15, red, 'text-anchor="middle" class="mono"')}</g>`;
  }
  function stamp(x, y, scale = 1, opacity = 1) {
    return `<g transform="translate(${x} ${y}) scale(${scale})" opacity="${opacity}">${rect(0, 0, 118, 132, '#290000', 'stroke="#c71510" stroke-width="3"')}${rect(0, 0, 118, 18, 'url(#dbm-hazard)')}${rect(0, 110, 118, 18, 'url(#dbm-hazard)')}${text(59, 45, '警報', 53, '#f31309', 'text-anchor="middle" class="jp"')}${rect(10, 64, 100, 9, '#c10b09')}${rect(10, 78, 100, 10, '#6a0705')}${text(59, 85, 'Q A P P', 15, '#e01a10', 'text-anchor="middle" class="mono"')}${rect(11, 94, 96, 9, '#c20a08')}</g>`;
  }
  function topTitle() {
    return `${polygon('472,44 968,44 1044,162 968,242 472,242 396,162', '#f0130e', '#090000', 7)}${polygon('492,60 948,60 1018,162 953,223 489,223 423,162', '#fa160f', '#8d0c0b', 2)}${rect(505, 100, 95, 74, 'url(#dbm-grid)', 'stroke="#bc110b" stroke-width="2"')}${rect(845, 100, 95, 74, 'url(#dbm-grid)', 'stroke="#bc110b" stroke-width="2"')}${text(720, 118, 'QAPP', 70, '#160100', 'text-anchor="middle" class="condensed"')}${text(720, 167, 'BANCO DE DADOS', 29, '#160100', 'text-anchor="middle" class="condensed"')}${text(720, 198, 'SISTEMA OPERACIONAL', 25, '#160100', 'text-anchor="middle" class="condensed"')}`;
  }
  function baseAlarm() {
    let out = rect(0, 0, 1440, 810, 'url(#dbm-back)') + rect(0, 0, 1440, 810, 'url(#dbm-grid)') + rect(0, 0, 1440, 810, 'url(#dbm-dots)');
    out += '<ellipse cx="720" cy="410" rx="640" ry="360" fill="#f20a071f" filter="url(#dbm-blur)"/>';
    out += rect(0, 0, 1440, 17, 'url(#dbm-hazard-red)') + rect(0, 793, 1440, 17, 'url(#dbm-hazard-red)') + rect(0, 0, 17, 810, 'url(#dbm-hazard-red)') + rect(1423, 0, 17, 810, 'url(#dbm-hazard-red)');
    out += rect(25, 24, 1390, 762, 'none', 'stroke="#620501" stroke-width="2"');
    for (let k = 0; k < 24; k++) {
      const y = 75 + k * 28, x = 30 + (k % 4) * 14;
      out += line(x, y, x + 245 + (k % 3) * 45, y, '#a90908', 1, 'opacity=".2"') + line(1120 - (k % 3) * 25, y, 1395, y, '#a90908', 1, 'opacity=".19"');
    }
    out += stamp(40, 35, .95, .95) + stamp(1280, 35, .95, .95) + stamp(140, 212, .97, .87) + stamp(1175, 210, .97, .84);
    out += stamp(62, 414, .87, .75) + stamp(1270, 416, .89, .82) + stamp(320, 317, .64, .58) + stamp(1033, 319, .63, .59);
    out += topTitle() + badge(347, 174, 'MÓDULOS', pad2(pages.length), 'PÁGINAS') + badge(1092, 174, 'SEÇÕES', pad2(sections.length), 'ATIVAS');
    return out;
  }
  function hexField() {
    let out = '<g>', counter = 0;
    for (let row = 0; row < 5; row++) {
      const rx = 40, ry = 35, step = 81.4;
      const width = [1030, 1160, 1180, 1055, 840][row];
      const y = 554 + row * 52;
      const count = Math.floor(width / step);
      const offset = (1440 - (count - 1) * step) / 2 + (row % 2 ? 0 : 4);
      for (let col = 0; col < count; col++) {
        const x = offset + col * step; counter++;
        const strong = counter % 7 === 0 || counter % 11 === 0 || (row === 2 && col % 4 === 0);
        out += `<g class="cell" style="--w:${(((counter * 31) % 19) / -10)}s;--d:${(2.9 + (counter % 6) * .24).toFixed(2)}s"><g class="cell-shape">${hex(x, y, rx, ry, strong ? '#d00a09' : '#150000', strong ? '#080000' : '#e51613', 2.5)}</g>`;
        out += text(x, y - 3, 'QAPP', 11, strong ? '#0e0101' : '#d4140e', 'text-anchor="middle" class="condensed"');
        out += text(x, y + 13, (col + row * 2) % 4 === 0 ? 'DB' : 'SQL', 9, strong ? '#240000' : '#9c110a', 'text-anchor="middle" class="mono"') + '</g>';
      }
    }
    return out + '</g>';
  }
  function link(url, label, inner, extra = '') {
    return `<g class="hot" data-url="${esc(url)}" role="link" tabindex="0" aria-label="${esc(label)}" ${extra}><title>${esc(label)}</title>${inner}</g>`;
  }

  // ---- Canal 01: módulos (hexágonos clicáveis dentro da placa central) ----
  function modulesScene() {
    let s = baseAlarm() + hexField();
    s += `<g>${polygon('366,256 1060,256 1100,309 1100,543 1060,577 367,577 332,541 332,304', '#050000', '#0e0000', 20)}${polygon('363,245 1076,245 1122,301 1122,556 1080,587 367,587 317,548 317,292', '#070000', 'url(#dbm-hazard-red)', 19)}${polygon('372,268 1069,268 1090,304 1090,543 1065,559 382,559 354,537 354,306', '#020000', '#8b0a07', 5)}`;
    s += text(386, 291, 'SISTEMA: QAPP', 22, red, 'class="condensed"') + text(1058, 291, 'MÓDULO: BANCO DE DADOS', 22, red, 'text-anchor="end" class="condensed"');
    s += text(386, 322, `USUÁRIO: ${esc(userName || '---')}`, 16, red, 'class="mono"') + text(1058, 322, 'DATA: --/--/----', 16, red, 'id="dbm-date" text-anchor="end" class="mono"');
    s += line(384, 340, 1057, 340, red, 3) + '</g>';
    const shown = pages.slice(0, 10);
    if (!shown.length) {
      s += text(720, 440, 'SEM MÓDULOS DISPONÍVEIS PARA O SEU PERFIL', 30, amber, 'text-anchor="middle" class="condensed"');
    } else {
      const cols = shown.length > 8 ? 5 : 4, rows = Math.ceil(shown.length / cols);
      const rx = cols === 5 ? 56 : 64, ry = rows > 1 ? 38 : 52, stepX = cols === 5 ? 126 : 142, stepY = 84;
      const y0 = rows > 1 ? 405 : 450;
      shown.forEach((p, i) => {
        const r = Math.floor(i / cols), inRow = Math.min(cols, shown.length - r * cols), c = i % cols;
        const x = 720 + (c - (inRow - 1) / 2) * stepX, y = y0 + r * stepY;
        const [l1, l2] = splitLabel(p.text);
        const size = fitSize(l1.length >= l2.length ? l1 : l2, 17, rx * 1.55);
        const inner = `<g class="cell-shape">${hex(x, y, rx, ry, '#a50d09', '#ef3319', 3)}</g>`
          + text(x, y - (l2 ? 15 : 8), esc(p.section).slice(0, 18).toUpperCase(), 8.5, '#ffd9c4', 'text-anchor="middle" class="mono"')
          + text(x, y + (l2 ? 2 : 10), esc(l1).toUpperCase(), size, '#fff1df', 'text-anchor="middle" class="condensed"')
          + (l2 ? text(x, y + 2 + size + 1, esc(l2).toUpperCase(), size, '#fff1df', 'text-anchor="middle" class="condensed"') : '');
        s += link(p.url, `${p.section}: ${p.text}`, inner, `data-label="${esc(p.text)}" data-cell="1" style="--w:${(i * -.37).toFixed(2)}s;--d:${(3 + (i % 4) * .3).toFixed(2)}s"`);
      });
    }
    s += text(720, 540, shown.length ? 'SELECIONE UM MÓDULO PARA ABRIR' : 'FALE COM O ADMINISTRADOR PARA LIBERAR ACESSO', 16, '#ee2110', 'text-anchor="middle" class="mono"');
    return s;
  }

  // ---- Canal 02: painel (relógio real, atalhos e páginas por seção) ----
  function largeStripe(y, h) { return rect(0, y, 1440, h, 'url(#dbm-hazard)') + rect(0, y, 1440, h, '#fa17092e') + line(0, y, 1440, y, '#bd1611', 4) + line(0, y + h, 1440, y + h, '#bd1611', 4); }
  function panelScene() {
    let s = rect(0, 0, 1440, 810, '#060000') + rect(0, 0, 1440, 810, 'url(#dbm-grid)');
    s += `<g opacity=".72">${rect(14, 12, 680, 340, '#280000')}${rect(710, 14, 720, 312, '#160000')}</g>`;
    s += '<ellipse cx="185" cy="100" rx="370" ry="185" fill="#d7190e55" filter="url(#dbm-blur)"/>' + rect(0, 0, 1440, 13, '#9e0f0c') + line(707, 0, 707, 810, '#4d0a09', 4);
    s += text(726, 36, 'ATALHOS DO BANCO DE DADOS', 22, red, 'class="condensed"') + text(1000, 36, `${pad2(pages.length)} PÁGINAS`, 22, amber, 'class="mono"');
    s += line(718, 85, 1434, 85, red, 4);
    pages.slice(0, 8).forEach((p, i) => {
      const y = 115 + i * 26, tag = String.fromCharCode(65 + i);
      const inner = rect(725, y - 11, 690, 22, 'transparent') + text(731, y, `LINK ${tag}:`, 13, red, 'class="mono"') + text(821, y, esc(`${p.section} / ${p.text}`).toUpperCase(), 14, amber, 'class="mono"');
      s += link(p.url, `${p.section}: ${p.text}`, inner);
    });
    if (pages.length > 8) s += text(731, 115 + 8 * 26, `+ ${pages.length - 8} OUTRAS PÁGINAS NO MENU LATERAL`, 12, red, 'class="mono" opacity=".7"');
    s += rect(36, 76, 663, 177, '#080000cc', 'stroke="#ac130c" stroke-width="2"');
    s += text(50, 61, '現在時間 / HORÁRIO DE BRASÍLIA', 22, red, 'class="mono"');
    s += text(64, 177, '00:00:00', 117, red, 'id="dbm-time" class="mono" letter-spacing="-8"');
    s += text(527, 215, 'QAPP', 30, red, 'class="condensed fast-blink"');
    s += largeStripe(241, 91) + rect(0, 331, 1440, 156, '#020000');
    s += text(73, 401, 'MÓDULO:', 40, red, 'class="mono"');
    s += text(404, 407, 'BANCO DE DADOS', 96, amber, 'class="condensed" stroke="#ed3413" stroke-width=".6"');
    s += largeStripe(488, 82);
    s += rect(572, 243, 296, 80, '#f8af36', 'stroke="#040000" stroke-width="5"') + text(720, 282, 'QAPP', 58, '#160201', 'text-anchor="middle" class="condensed"');
    s += rect(568, 499, 304, 64, '#f1a232', 'stroke="#030000" stroke-width="5"') + text(720, 531, 'DB', 50, '#160201', 'text-anchor="middle" class="condensed"');
    s += rect(21, 579, 676, 208, '#070000', 'stroke="#b80d0b" stroke-width="3"') + text(50, 602, 'QAPP / PÁGINAS POR SEÇÃO', 16, red, 'class="mono"');
    const max = Math.max(1, ...sections.map(x => x.items.length));
    sections.slice(0, 4).forEach((sec, i) => {
      const y = 640 + i * 36, n = sec.items.length;
      s += text(50, y, esc(sec.title).toUpperCase().slice(0, 22), 17, amber, 'class="condensed"') + text(330, y, pad2(n), 22, red, 'class="mono"');
      for (let b = 0; b < 12; b++) s += rect(380 + b * 24, y - 10, 16, 20, '#c1140d', `opacity="${b < Math.ceil(n / max * 12) ? .95 : .2}"`);
    });
    s += line(707, 576, 707, 795, '#e11610', 3) + text(732, 604, 'ACESSO RÁPIDO', 17, red, 'class="mono"');
    s += text(732, 650, 'ABRA UM LINK ACIMA OU USE', 15, red, 'class="mono"') + text(732, 676, 'O MENU LATERAL DO QAPP.', 15, red, 'class="mono"');
    s += text(732, 740, 'DATA', 18, red, 'class="mono"') + text(820, 736, '--/--/----', 46, amber, 'id="dbm-date2" class="mono"');
    s += text(1288, 788, 'QAPP / DB', 18, red, 'class="mono"') + rect(0, 800, 1440, 10, '#520505');
    return s;
  }

  // ---- Canal 03: seções (hexágonos grandes + páginas de cada seção) ----
  function sectionsScene() {
    let s = baseAlarm() + hexField();
    s += rect(150, 250, 1140, 295, '#050000', 'stroke="#bb130e" stroke-width="2"');
    if (!sections.length) return s + text(720, 410, 'SEM SEÇÕES DISPONÍVEIS PARA O SEU PERFIL', 30, amber, 'text-anchor="middle" class="condensed"');
    const shown = sections.slice(0, 4), step = 280;
    shown.forEach((sec, i) => {
      const x = 720 + (i - (shown.length - 1) / 2) * step, y = 305;
      const [l1, l2] = splitLabel(sec.title);
      const inner = `<g class="cell-shape">${hex(x, y, 120, 48, i % 2 ? '#250200' : '#a50d09', '#ef3319', 3)}</g>`
        + text(x, y - 15, `SEÇÃO ${pad2(i + 1)}`, 12, '#ffe5d9', 'text-anchor="middle" class="mono"')
        + text(x, y + 6, esc(l1 + (l2 ? ' ' + l2 : '')).toUpperCase(), fitSize(sec.title, 22, 190), '#fff1df', 'text-anchor="middle" class="condensed"')
        + text(x, y + 29, `${pad2(sec.items.length)} PÁGINA${sec.items.length === 1 ? '' : 'S'}`, 13, '#ffd9c4', 'text-anchor="middle" class="mono"');
      s += link(sec.items[0].url, `${sec.title}: abrir ${sec.items[0].text}`, inner, `style="--w:${(i * -.5)}s;--d:3.4s"`);
      sec.items.slice(0, 5).forEach((it, j) => {
        const ty = 380 + j * 33;
        s += link(it.url, `${sec.title}: ${it.text}`, rect(x - 124, ty - 14, 248, 28, '#120000', 'stroke="#8c2118" stroke-width="1.5"') + text(x, ty, esc(it.text).toUpperCase().slice(0, 22), 14, amber, 'text-anchor="middle" class="mono"'));
      });
    });
    s += text(720, 532, 'CLIQUE NA SEÇÃO OU EM UMA PÁGINA PARA ABRIR', 14, red, 'text-anchor="middle" class="mono"');
    return s;
  }

  for (const [key, el] of Object.entries({ modules: modulesScene, panel: panelScene, sections: sectionsScene })) scenes[key].innerHTML = el();

  // ---- Comportamento ----
  const channelNames = { modules: '01 / MÓDULOS', panel: '02 / PAINEL', sections: '03 / SEÇÕES' };
  const modeButtons = [...root.querySelectorAll('button[data-mode]')];
  function setMode(next) {
    if (!scenes[next]) return;
    mode = next;
    monitor.dataset.mode = next;
    for (const [name, el] of Object.entries(scenes)) { el.classList.toggle('active', name === next); el.setAttribute('aria-hidden', String(name !== next)); }
    modeButtons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === next)));
    readout.textContent = `QAPP / BANCO DE DADOS / CANAL ${channelNames[next]}`;
    tickClock();
    if (settings.glitch && !paused && !reduceMotion) glitch();
  }
  function glitch() {
    monitor.classList.add('glitch');
    clearTimeout(glitchTimer);
    glitchTimer = setTimeout(() => monitor.classList.remove('glitch'), 190);
  }
  function showToast(message) {
    clearTimeout(toastTimer);
    toast.textContent = message;
    toast.classList.add('show');
    toastTimer = setTimeout(() => toast.classList.remove('show'), 1400);
  }
  function ripple(group) {
    if (!settings.hex || !group) return;
    const shape = group.querySelector('polygon');
    if (!shape) return;
    const b = shape.getBBox();
    const c = document.createElementNS(NS, 'circle');
    c.classList.add('svg-ripple');
    c.setAttribute('cx', b.x + b.width / 2); c.setAttribute('cy', b.y + b.height / 2); c.setAttribute('r', 21);
    group.append(c);
    setTimeout(() => c.remove(), 700);
  }
  function openLink(group) {
    const url = group && group.dataset.url;
    if (!url) return;
    ripple(group);
    monitor.classList.remove('shockwave'); void monitor.getBoundingClientRect(); monitor.classList.add('shockwave');
    showToast(`ABRINDO / ${(group.getAttribute('aria-label') || '').toUpperCase()}`);
    setTimeout(() => { window.location.href = url; }, reduceMotion ? 0 : 260);
  }
  svg.addEventListener('click', e => openLink(e.target.closest('.hot')));
  svg.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const t = e.target.closest('.hot');
    if (t) { e.preventDefault(); openLink(t); }
  });
  svg.addEventListener('pointerover', e => {
    const t = e.target.closest('.hot');
    if (t) readout.textContent = `ABRIR / ${(t.getAttribute('aria-label') || '').toUpperCase()}`;
  });
  svg.addEventListener('pointerleave', () => { readout.textContent = `QAPP / BANCO DE DADOS / CANAL ${channelNames[mode]}`; });
  modeButtons.forEach(b => b.addEventListener('click', () => setMode(b.dataset.mode)));

  const fmtTime = new Intl.DateTimeFormat('pt-BR', { timeZone: 'America/Sao_Paulo', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
  const fmtDate = new Intl.DateTimeFormat('pt-BR', { timeZone: 'America/Sao_Paulo', day: '2-digit', month: '2-digit', year: 'numeric' });
  function tickClock() {
    const now = new Date();
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    set('dbm-time', fmtTime.format(now));
    set('dbm-date', `DATA: ${fmtDate.format(now)}`);
    set('dbm-date2', fmtDate.format(now));
  }
  setInterval(() => { if (!paused && !document.hidden) tickClock(); }, 1000);
  // Interferência ocasional e discreta, só se o efeito estiver ligado.
  setInterval(() => { if (!paused && !document.hidden && settings.glitch && !reduceMotion && Math.random() < .14) glitch(); }, 4000);

  // Controles
  const fxButton = document.getElementById('dbm-fx-toggle');
  const fxPanel = document.getElementById('dbm-fx-panel');
  function applySettings() {
    monitor.classList.toggle('crt', !!settings.crt);
    monitor.classList.toggle('sweeping', !!settings.sweep);
    monitor.classList.toggle('hex-motion', !!settings.hex);
    for (const key of ['crt', 'sweep', 'glitch', 'hex']) { const box = document.getElementById('dbm-fx-' + key); if (box) box.checked = !!settings[key]; }
  }
  for (const key of ['crt', 'sweep', 'glitch', 'hex']) {
    const box = document.getElementById('dbm-fx-' + key);
    if (box) box.addEventListener('change', () => { settings[key] = box.checked; saveSettings(); applySettings(); });
  }
  function toggleFx(show) {
    fxPanel.hidden = !show;
    fxButton.setAttribute('aria-expanded', String(show));
  }
  fxButton.addEventListener('click', () => toggleFx(fxPanel.hidden));
  document.addEventListener('click', e => { if (!fxPanel.hidden && !e.target.closest('.dbm-fx')) toggleFx(false); });
  fxPanel.addEventListener('keydown', e => { if (e.key === 'Escape') { toggleFx(false); fxButton.focus(); } });
  const pauseBtn = document.getElementById('dbm-pause');
  pauseBtn.addEventListener('click', () => {
    paused = !paused;
    monitor.classList.toggle('paused', paused);
    pauseBtn.setAttribute('aria-pressed', String(paused));
    pauseBtn.textContent = paused ? 'Retomar' : 'Pausar';
  });
  document.getElementById('dbm-full').addEventListener('click', async () => {
    try {
      if (!document.fullscreenElement) await document.getElementById('dbm-stage').requestFullscreen();
      else await document.exitFullscreen();
    } catch (e) { showToast('TELA CHEIA INDISPONÍVEL'); }
  });

  applySettings();
  setMode('modules');
})();
