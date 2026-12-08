// Carro 3D de referência para lançamento de defeitos.
// Cada painel é uma malha com userData.peca = código do catálogo (peca_catalogo.codigo).
// O formato da carroceria depende do modelo: MONTADORES[codigo do modelo], ou o genérico.
// Modelos de arquivo .glb podem ter partes móveis (portas e tampa) para marcar defeitos no interior.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { montarC655, montarC928, montarT19 } from './carro_unik.js';
import { montarUNIT } from './carro_unit.js';
import { montarT18 } from './carro_tiggo8.js';
import { montarT1E } from './carro_tiggo7.js';

const L = 4.5, W = 1.86;            // comprimento (x: +frente) e largura (z: +RH)
const ZS = W / 2;                   // face lateral
const RODA = { r: 0.36, xf: 1.4, xr: -1.4, arco: 0.46 };

const COR_TINTA = { WAP: 0xf2f2ee, GRB: 0x4a4a52, BLP: 0x1d1f24, BLU: 0x0f264c };

// modelo (modelo.codigo) -> função que monta a carroceria
// (pode devolver uma Promise quando o carro vem de arquivo .glb)
const MONTADORES = { C655: montarC655, C928: montarC928, S202: montarUNIT, T18: montarT18, T1E: montarT1E, T19: montarT19 };
// modelos mostrados com o carro de outro modelo (UNI-K): a tela avisa
const ILUSTRATIVOS = new Set(['C655', 'C928', 'T19']);

function perfilLateral() {
  // silhueta completa do carro vista de lado (x, y), com caixas de roda
  const s = new THREE.Shape();
  s.moveTo(2.26, 0.26);
  s.lineTo(2.30, 0.74); s.lineTo(2.12, 0.94); s.lineTo(1.12, 1.0);
  s.lineTo(0.48, 1.42); s.lineTo(-1.58, 1.44); s.lineTo(-1.98, 1.08);
  s.lineTo(-2.22, 0.98); s.lineTo(-2.28, 0.42); s.lineTo(-2.24, 0.26);
  s.lineTo(RODA.xr - 0.44, 0.26);
  s.absarc(RODA.xr, 0.36, RODA.arco, Math.PI - 0.22, 0.22, true);
  s.lineTo(RODA.xf - 0.44, 0.26);
  s.absarc(RODA.xf, 0.36, RODA.arco, Math.PI - 0.22, 0.22, true);
  s.lineTo(2.26, 0.26);
  return s;
}

function painelLado(pontos) {
  const s = new THREE.Shape();
  s.moveTo(pontos[0][0], pontos[0][1]);
  for (const p of pontos.slice(1)) s.lineTo(p[0], p[1]);
  return s;
}

function extrudar(shape, prof, bisel = 0.012) {
  const g = new THREE.ExtrudeGeometry(shape, { depth: prof, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 2, curveSegments: 24 });
  g.computeVertexNormals();
  return g;
}

/* carro genérico (usado nos modelos que ainda não têm carroceria própria) */
function montarGenerico({ add, enfeite, m }) {
  // núcleo (silhueta escura, por baixo dos painéis)
  const nucleo = add(extrudar(perfilLateral(), W - 0.16, 0.03), m.corpo);
  nucleo.position.z = -(W - 0.16) / 2;

  // painéis laterais (LH: z negativo, RH: z positivo)
  const lateral = {
    'PT FR': painelLado([[0.0, 0.97], [0.0, 0.33], [0.99, 0.33], [0.99, 0.97]]),
    'PT RR': painelLado([[-0.93, 0.97], [-0.93, 0.33], [-0.03, 0.33], [-0.03, 0.97]]),
  };
  // painéis com caixa de roda
  lateral.PRL = (() => { const s = new THREE.Shape(); s.moveTo(1.02, 0.97); s.lineTo(1.02, 0.6); s.absarc(RODA.xf, 0.36, RODA.arco + 0.015, Math.PI - 0.55, 0.32, true); s.lineTo(2.1, 0.5); s.lineTo(2.12, 0.92); s.lineTo(1.02, 0.97); return s; })();
  lateral.LAT = (() => { const s = new THREE.Shape(); s.moveTo(-0.96, 0.97); s.lineTo(-0.96, 0.6); s.absarc(RODA.xr, 0.36, RODA.arco + 0.015, 0.55, Math.PI - 0.32, false); s.lineTo(-2.24, 0.5); s.lineTo(-2.2, 0.97); s.lineTo(-0.96, 0.97); return s; })();

  for (const lado of ['LH', 'RH']) {
    const z = lado === 'RH' ? ZS - 0.045 : -ZS + 0.005;
    for (const [cod, shape] of Object.entries(lateral)) {
      const p = add(extrudar(shape, 0.04, 0.01), m.tinta, `${cod} ${lado}`);
      p.position.z = z;
    }
    // vidros laterais (pertencem às portas / lateral)
    const vFR = new THREE.Shape(); vFR.moveTo(0.04, 1.0); vFR.lineTo(0.96, 1.0); vFR.lineTo(0.5, 1.37); vFR.lineTo(0.04, 1.38);
    const vRR = new THREE.Shape(); vRR.moveTo(-0.9, 1.0); vRR.lineTo(-0.06, 1.0); vRR.lineTo(-0.06, 1.38); vRR.lineTo(-0.9, 1.38);
    const vQ = new THREE.Shape(); vQ.moveTo(-1.62, 1.0); vQ.lineTo(-0.98, 1.0); vQ.lineTo(-0.98, 1.37); vQ.lineTo(-1.42, 1.37);
    const zv = lado === 'RH' ? 0.872 : -0.902;
    add(extrudar(vFR, 0.03, 0.004), m.vidro, `PT FR ${lado}`, `Porta dianteira ${lado} (vidro)`).position.z = zv;
    add(extrudar(vRR, 0.03, 0.004), m.vidro, `PT RR ${lado}`, `Porta traseira ${lado} (vidro)`).position.z = zv;
    add(extrudar(vQ, 0.03, 0.004), m.vidro, `LAT ${lado}`, `Lateral traseira ${lado} (vidro)`).position.z = zv;
    // soleira
    const slr = add(new THREE.BoxGeometry(1.95, 0.09, 0.07), m.plast, `SLR ${lado}`);
    slr.position.set(0.03, 0.29, lado === 'RH' ? ZS - 0.02 : -ZS + 0.02);
    // retrovisor
    const ret = add(new THREE.BoxGeometry(0.2, 0.13, 0.2), m.tinta, `RETROVISOR ${lado}`);
    ret.position.set(0.86, 1.06, lado === 'RH' ? ZS + 0.09 : -ZS - 0.09);
    // rodas
    for (const [eixo, x] of [['FR', RODA.xf], ['RR', RODA.xr]]) {
      const zr = lado === 'RH' ? ZS - 0.16 : -ZS + 0.16;
      const pneu = add(new THREE.CylinderGeometry(RODA.r, RODA.r, 0.26, 36), m.pneu, `RODA ${eixo} ${lado}`);
      pneu.rotation.x = Math.PI / 2; pneu.position.set(x, RODA.r, zr);
      const aro = enfeite(new THREE.CylinderGeometry(RODA.r * 0.62, RODA.r * 0.62, 0.27, 24), m.aro, pneu);
      aro.rotation.x = Math.PI / 2; aro.position.set(x, RODA.r, zr + (lado === 'RH' ? 0.005 : -0.005));
    }
    // farol e lanterna
    const far = add(new THREE.BoxGeometry(0.14, 0.12, 0.42), m.farol, `FAROL ${lado}`);
    far.position.set(2.2, 0.84, lado === 'RH' ? 0.58 : -0.58); far.rotation.z = -0.35;
    const lan = add(new THREE.BoxGeometry(0.1, 0.14, 0.36), m.lant, `LANTERNA ${lado}`);
    lan.position.set(-2.25, 0.9, lado === 'RH' ? 0.68 : -0.68);
  }

  // portinhola (LH, na lateral traseira)
  const port = add(new THREE.CylinderGeometry(0.085, 0.085, 0.02, 24), m.tinta, 'PORTINHOLA');
  port.rotation.x = Math.PI / 2; port.position.set(-1.78, 0.84, -ZS - 0.03);

  // capô (inclinado)
  const capo = add(new THREE.BoxGeometry(1.02, 0.04, W - 0.2), m.tinta, 'CAPO');
  capo.position.set(1.62, 0.985, 0); capo.rotation.z = -0.06;
  // para-brisa
  const pb = add(new THREE.BoxGeometry(0.78, 0.025, W - 0.3), m.vidro, 'PARA-BRISA');
  pb.position.set(0.8, 1.215, 0); pb.rotation.z = -Math.atan2(0.42, 0.64);
  // teto
  add(new THREE.BoxGeometry(2.02, 0.04, W - 0.34), m.tinta, 'TETO').position.set(-0.55, 1.455, 0);
  // spoiler
  const spl = add(new THREE.BoxGeometry(0.22, 0.05, W - 0.4), m.tinta, 'SPL'); spl.position.set(-1.62, 1.48, 0); spl.rotation.z = 0.12;
  // vigia
  const vg = add(new THREE.BoxGeometry(0.5, 0.025, W - 0.42), m.vidro, 'VIGIA');
  vg.position.set(-1.78, 1.26, 0); vg.rotation.z = Math.atan2(0.36, 0.4);
  // tampa traseira
  const tpm = add(new THREE.BoxGeometry(0.05, 0.5, W - 0.36), m.tinta, 'TPM'); tpm.position.set(-2.285, 0.74, 0); tpm.rotation.z = 0.05;
  // para-choques
  const pchf = add(new THREE.BoxGeometry(0.22, 0.46, W - 0.02), m.tinta, 'PCH FR'); pchf.position.set(2.2, 0.5, 0);
  enfeite(new THREE.BoxGeometry(0.03, 0.18, 0.9), m.plast, pchf).position.set(2.32, 0.6, 0);
  const pchr = add(new THREE.BoxGeometry(0.2, 0.42, W - 0.02), m.tinta, 'PCH RR'); pchr.position.set(-2.24, 0.44, 0);

  return { centroY: 0.75 };
}

// Um só renderizador para a página toda. Criar um a cada visita abria um contexto WebGL novo e
// mandava de novo à placa de vídeo texturas e shaders (~0,6 s no primeiro quadro); assim eles ficam.
let RENDER = null, AMBIENTE = null, ATIVO = null;
function renderizador() {
  if (!RENDER) {
    RENDER = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    RENDER.outputColorSpace = THREE.SRGBColorSpace;
    RENDER.toneMapping = THREE.ACESFilmicToneMapping; RENDER.toneMappingExposure = 1.05;
    RENDER.domElement.style.touchAction = 'none';
    RENDER.domElement.style.display = 'block';
    AMBIENTE = new THREE.PMREMGenerator(RENDER).fromScene(new RoomEnvironment(), 0.04).texture;
  }
  RENDER.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  return RENDER;
}

export function criarCarro(container, opcoes = {}) {
  if (ATIVO) ATIVO.destruir();                  // o renderizador é um só: o carro anterior sai antes
  const cena = new THREE.Scene();
  cena.background = new THREE.Color(0xe4e4e6);
  const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 100);
  const render = renderizador();
  container.appendChild(render.domElement);
  cena.environment = AMBIENTE;
  const eventos = new AbortController(), { signal } = eventos;   // tira os eventos do canvas ao sair
  let sujo = 2;                                 // quadros a desenhar mesmo sem movimento (ver laco)
  const pedir = () => { sujo = 2; };
  cena.add(new THREE.HemisphereLight(0xffffff, 0x8a96a8, 0.6));
  const sol = new THREE.DirectionalLight(0xffffff, 1.2); sol.position.set(4, 7, 5); cena.add(sol);
  const contra = new THREE.DirectionalLight(0xffffff, 0.7); contra.position.set(-5, 3, -4); cena.add(contra);

  // piso com sombra suave
  const piso = new THREE.Mesh(new THREE.CircleGeometry(4.2, 48), new THREE.MeshBasicMaterial({ color: 0xd6d6d9 }));
  piso.rotation.x = -Math.PI / 2; piso.position.y = 0.0; cena.add(piso);
  const somb = new THREE.Mesh(new THREE.PlaneGeometry(4.8, 2.0), new THREE.MeshBasicMaterial({ color: 0x9aa6b6, transparent: true, opacity: 0.35 }));
  somb.rotation.x = -Math.PI / 2; somb.position.y = 0.002; cena.add(somb);

  const carro = new THREE.Group(); cena.add(carro);
  const { pecas, add, enfeite, marcar } = registro(carro);
  const ctx = { add, enfeite, marcar, carro, cor: opcoes.cor };
  const montar = MONTADORES[opcoes.modelo] || montarGenerico;

  // ---------- câmera e controles ----------
  const ctl = new OrbitControls(camera, render.domElement);
  ctl.enableDamping = true; ctl.dampingFactor = 0.08; ctl.enablePan = false;
  ctl.minDistance = 1.2; ctl.maxDistance = 11; ctl.maxPolarAngle = Math.PI * 0.49;
  const centro = new THREE.Vector3(0, 0.75, 0);
  ctl.target.copy(centro);

  // ---------- partes móveis (portas e tampa) ----------
  let pivos = [];                 // pivo.userData.movel = { id, eixo, angulo, caixa, abertura, alvo }
  let abrirPara = () => null;     // código da peça -> ids a abrir (os demais fecham) ou null
  let internas = new Set();       // peças vistas por dentro (câmera e pinos diferentes)
  let cofre = new Set();          // peças do cofre do motor (vistas de cima, com o capô aberto)
  const ehPorta = id => id.startsWith('PT');
  function abrir(ids, aberto) {
    for (const p of pivos) { const m = p.userData.movel; if (ids === null || ids.includes(m.id)) m.alvo = aberto ? 1 : 0; }
    opcoes.aoMudarPortas?.(estadoPortas());
  }
  function estadoPortas() {
    const ab = f => pivos.filter(p => f(p.userData.movel.id)).some(p => p.userData.movel.alvo > 0);
    const tem = id => pivos.some(p => p.userData.movel.id === id);
    return {
      portas: ab(ehPorta), tampa: ab(id => id === 'TAMPA'), capo: ab(id => id === 'CAPO'),
      temPortas: pivos.some(p => ehPorta(p.userData.movel.id)), temTampa: tem('TAMPA'), temCapo: tem('CAPO'),
    };
  }
  function animarMoveis() {
    for (const p of pivos) {
      const m = p.userData.movel; if (m.abertura === m.alvo) continue;
      const passo = 0.045, dif = m.alvo - m.abertura;
      m.abertura = Math.abs(dif) <= passo ? m.alvo : m.abertura + Math.sign(dif) * passo;
      const e = m.abertura < 0.5 ? 2 * m.abertura * m.abertura : 1 - Math.pow(-2 * m.abertura + 2, 2) / 2;
      p.rotation[m.eixo] = e * m.angulo;
    }
  }
  // pivô que carrega a peça (para pinos e pontos de peças que abrem); havendo vários, o que contém o ponto
  function pivoDaPeca(peca, ponto) {
    if (!peca) return null;
    const cand = pivos.filter(p => { let tem = false; p.traverse(o => { if (o.userData.peca === peca) tem = true; }); return tem; });
    if (cand.length <= 1) return cand[0] || null;
    const v = new THREE.Vector3(ponto.x, ponto.y, ponto.z);
    return cand.reduce((a, b) => a.userData.movel.caixa.distanceToPoint(v) <= b.userData.movel.caixa.distanceToPoint(v) ? a : b);
  }
  // coloca um objeto na posição (coordenadas do carro com tudo fechado), acompanhando a porta se for o caso
  function colocar(obj, pos, peca, pai) {
    const piv = pivoDaPeca(peca, pos);
    if (piv) { obj.position.copy(pos).sub(piv.position); piv.add(obj); } else { obj.position.copy(pos); pai.add(obj); }
  }

  function aplicarMedidas(dim) {
    // ajuste fino de comprimento; os pontos de defeito ficam nas coordenadas internas do carro
    if (dim?.escalaX) carro.scale.x = dim.escalaX;
    if (dim?.centroY) { centro.y = dim.centroY; ctl.target.copy(centro); }
    if (dim?.pivos) pivos = dim.pivos;
    if (dim?.abrirPara) abrirPara = dim.abrirPara;
    if (dim?.internas) internas = dim.internas;
    if (dim?.cofre) cofre = dim.cofre;
  }

  const VISTAS = {
    geral: [5.4, 3.0, 5.0], frente: [6.5, 1.6, 0], traseira: [-6.5, 1.6, 0],
    lh: [0.2, 1.8, -6.6], rh: [0.2, 1.8, 6.6], topo: [0.01, 7.6, 0.01],
  };
  camera.position.set(...VISTAS.geral);

  let anim = null;
  function voar(pos, alvo, ms = 650) {
    const p0 = camera.position.clone(), t0 = ctl.target.clone(), ini = performance.now();
    anim = () => {
      const k = Math.min(1, (performance.now() - ini) / ms), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      camera.position.lerpVectors(p0, pos, e); ctl.target.lerpVectors(t0, alvo, e);
      if (k >= 1) anim = null;
    };
  }
  function vista(nome) { const v = VISTAS[nome] || VISTAS.geral; voar(new THREE.Vector3(...v), centro); }

  // ---------- pinos ----------
  const pinos = new THREE.Group(); carro.add(pinos);
  function spriteNumero(txt, cor) {
    const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
    g.fillStyle = cor; g.beginPath(); g.arc(64, 64, 54, 0, Math.PI * 2); g.fill();
    g.lineWidth = 10; g.strokeStyle = '#fff'; g.stroke();
    g.fillStyle = '#fff'; g.font = 'bold 60px system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(txt, 64, 68);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: true }));
    sp.scale.set(0.2, 0.2, 1); sp.renderOrder = 10; return sp;
  }
  // desloca o pino um pouco para fora da superfície, para não ficar enterrado na peça;
  // no interior, puxa só um pouco para o meio da cabine
  function paraFora(p, peca) {
    const v = new THREE.Vector3(p.x, p.y, p.z);
    if (internas.has(peca)) return v.add(new THREE.Vector3(-0.3, 0.85, 0).sub(v).normalize().multiplyScalar(0.04));
    if (cofre.has(peca)) return v.add(new THREE.Vector3(0, 0.05, 0));
    const d = new THREE.Vector3();
    if (Math.abs(v.z) > 0.7) d.set(0, 0, Math.sign(v.z)); else if (v.y > 0.95 && Math.abs(v.x) < 2.0) d.set(0, 1, 0); else d.set(Math.sign(v.x), 0.2, 0);
    return v.add(d.normalize().multiplyScalar(0.11));
  }
  let ultimosPinos = [];
  function definirPinos(lista) {
    ultimosPinos = lista;
    pinos.clear();
    for (const p of pivos) p.children.filter(o => o.userData.pino).forEach(o => p.remove(o));
    lista.forEach(p => {
      if (p.x == null) return;
      const s = spriteNumero(String(p.n), p.cor || '#b3261e'); s.userData.pino = p;
      colocar(s, paraFora(p, p.peca), p.peca, pinos);
    });
  }
  let pinoNovo = null;
  function marcarNovo(pt) {
    if (pinoNovo) { pinoNovo.parent?.remove(pinoNovo); pinoNovo = null; }
    if (!pt) return;
    pinoNovo = spriteNumero('+', '#e0a100'); pinoNovo.scale.set(0.24, 0.24, 1);
    colocar(pinoNovo, paraFora(pt, selecionada), selecionada, carro);
  }
  const todosPinos = () => { const l = [...pinos.children]; for (const p of pivos) l.push(...p.children); return l.filter(o => o.userData.pino); };

  // ---------- balões da foto sobre os pinos (HTML, seguem o pino enquanto a câmera se mexe) ----------
  const baloes = {};   // chave ('fixo' = defeito clicado, 'hover' = defeito sob o mouse) -> { el, id }
  function balao(chave, id, html, cor) {
    const atual = baloes[chave];
    if (id == null) { if (atual) { atual.el.remove(); delete baloes[chave]; } return; }
    if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
    const b = atual || (baloes[chave] = { el: document.createElement('div') });
    if (!atual) { b.el.className = 'balao3d ' + chave; container.appendChild(b.el); }
    b.id = id; b.el.innerHTML = html; b.el.style.setProperty('--cor', cor || '#5b6778');
    posicionarBaloes();
  }
  function posicionarBaloes() {
    const w = container.clientWidth, h = container.clientHeight;
    for (const b of Object.values(baloes)) {
      const sp = todosPinos().find(o => o.userData.pino.id === b.id);
      if (!sp) { b.el.hidden = true; continue; }
      const v = sp.getWorldPosition(new THREE.Vector3()).project(camera);
      const x = (v.x + 1) / 2 * w, y = (1 - v.y) / 2 * h;
      b.el.hidden = v.z > 1;
      b.el.classList.toggle('baixo', y < 190);
      b.el.style.left = Math.max(94, Math.min(w - 94, x)) + 'px'; b.el.style.top = y + 'px';
    }
  }

  // ---------- seleção ----------
  let modo = 'peca';          // 'peca' -> escolher região ; 'ponto' -> marcar ponto na peça escolhida ; 'parado'
  let selecionada = null;
  function destacar(codigo) {
    selecionada = codigo;
    // peças e enfeites (aro, grade, molduras) seguem o destaque da peça a que pertencem;
    // percorre a árvore toda porque o carro de arquivo .glb tem as malhas em subgrupos
    const malhas = []; carro.traverse(o => { if (o.userData.base) malhas.push(o); });
    for (const m of malhas) {
      const b = m.userData.base;
      const dona = m.userData.alvo || m, mt = m.material;
      if (!codigo) { mt.transparent = b.transparent; mt.opacity = b.opacity; mt.emissive.setHex(b.emissive); mt.emissiveIntensity = b.ei; }
      else if (dona.userData.peca === codigo) { mt.transparent = b.transparent; mt.opacity = b.opacity; mt.emissive.setHex(0x2f6fd6); mt.emissiveIntensity = 0.6; }
      else { mt.transparent = true; mt.opacity = 0.28; mt.emissive.setHex(b.emissive); mt.emissiveIntensity = b.ei; }
      mt.needsUpdate = true;
    }
  }
  function focarPeca(codigo) {
    const malhas = pecas.filter(m => m.userData.peca === codigo); if (!malhas.length) return;
    const caixa = new THREE.Box3(); malhas.forEach(m => caixa.expandByObject(m));
    const c = caixa.getCenter(new THREE.Vector3()), tam = caixa.getSize(new THREE.Vector3()).length();
    if (codigo === 'FORRO DE PORTA') {            // portas abertas: vê o lado de dentro das portas LH, por trás
      voar(new THREE.Vector3(-2.2, 1.9, -2.6), new THREE.Vector3(0.1, 0.8, -1.0)); return;
    }
    if (cofre.has(codigo)) {                      // cofre: de cima e da frente, com o capô aberto
      // inclinação menor que a do capô aberto: a câmera passa por baixo dele mesmo nas peças junto da parede de fogo
      const dir = new THREE.Vector3(1, 0.95, c.z * 0.6).normalize();
      voar(c.clone().add(dir.multiplyScalar(Math.max(1.6, tam * 1.5))), c); return;
    }
    if (internas.has(codigo)) {                   // interior: pelo vão da porta LH aberta, um pouco de cima
      const lado = c.z > 0.25 ? 1 : -1, porta = c.x < -1.3 ? -1 : 1;
      const dir = porta < 0 ? new THREE.Vector3(-1, 0.55, 0.25 * lado) : new THREE.Vector3(0.15, 0.55, lado);
      voar(c.clone().add(dir.normalize().multiplyScalar(Math.max(2.0, tam * 1.6))), c); return;
    }
    const dir = c.clone().sub(new THREE.Vector3(0, 0.55, 0));
    if (Math.abs(c.z) > 0.6) dir.set(dir.x * 0.25, 0.25, Math.sign(c.z));
    else if (c.y > 1.15) dir.set(dir.x * 0.3, 1, 0.35);
    else dir.set(Math.sign(c.x), 0.35, 0.3);
    dir.normalize();
    voar(c.clone().add(dir.multiplyScalar(Math.max(2.3, tam * 2.0))), c);
  }

  // ponto clicado -> coordenadas do carro com as portas fechadas (é o que fica gravado)
  function pontoFechado(objeto, ponto) {
    // sobe até o pivô (as malhas também têm userData.movel, só com o nome da parte: não servem)
    let piv = objeto; while (piv && !pivos.includes(piv)) piv = piv.parent;
    if (piv) return piv.worldToLocal(ponto.clone()).add(piv.position);
    return carro.worldToLocal(ponto.clone());
  }

  const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
  let baixo = null;
  render.domElement.addEventListener('pointerdown', e => { baixo = { x: e.clientX, y: e.clientY }; }, { signal });
  render.domElement.addEventListener('pointerup', e => {
    if (!baixo || Math.hypot(e.clientX - baixo.x, e.clientY - baixo.y) > 7) { baixo = null; return; }
    baixo = null;
    const r = render.domElement.getBoundingClientRect();
    ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    // pino existente?
    const hp = ray.intersectObjects(todosPinos(), false)[0];
    if (hp && modo !== 'ponto') { opcoes.aoTocarPino?.(hp.object.userData.pino); return; }
    const alvos = pecas.concat(carro.children.filter(o => o.userData.alvo));
    const hits = ray.intersectObjects(alvos, false).map(h => ({ ...h, malha: h.object.userData.alvo || h.object }));
    if (modo === 'peca') {
      const h = hits[0]; if (!h) return;
      opcoes.aoEscolherPeca?.(h.malha.userData.peca, h.malha.userData.nome);
    } else if (modo === 'ponto') {
      const h = hits.find(x => x.malha.userData.peca === selecionada);
      if (!h) { opcoes.aoErrarPonto?.(); return; }
      const local = pontoFechado(h.object, h.point);
      marcarNovo(local);
      opcoes.aoMarcarPonto?.({ x: +local.x.toFixed(4), y: +local.y.toFixed(4), z: +local.z.toFixed(4) });
    }
  }, { signal });

  render.domElement.addEventListener('pointerleave', () => opcoes.aoPassar?.(null), { signal });
  // dica ao passar o mouse
  render.domElement.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse' || !opcoes.aoPassar) return;
    const r = render.domElement.getBoundingClientRect();
    ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    const hp = modo !== 'ponto' && opcoes.aoPassarPino ? ray.intersectObjects(todosPinos(), false)[0] : null;
    if (opcoes.aoPassarPino) opcoes.aoPassarPino(hp ? hp.object.userData.pino : null);
    if (hp) { render.domElement.style.cursor = 'pointer'; return; }
    const alvos = pecas.concat(carro.children.filter(o => o.userData.alvo));
    const h = ray.intersectObjects(alvos, false)[0];
    const m = h ? (h.object.userData.alvo || h.object) : null;
    render.domElement.style.cursor = m && (modo === 'peca' || m.userData.peca === selecionada) ? 'pointer' : 'grab';
    opcoes.aoPassar(m ? m.userData.nome : null);
  }, { signal });

  function ajustar() {
    const w = container.clientWidth, h = container.clientHeight;
    render.setSize(w, h, false); render.domElement.style.width = w + 'px'; render.domElement.style.height = h + 'px';
    camera.aspect = w / h; camera.updateProjectionMatrix();
    pedir();
  }
  const ro = new ResizeObserver(ajustar); ro.observe(container); ajustar();
  let vivo = true;
  // Desenha só quando algo muda: câmera girando (inclusive o deslize do damping), voo de câmera, porta
  // abrindo ou pedido pela API/toque. Parado, redesenha a cada 0,5 s (pega textura que chega depois).
  // Antes desenhava 60 vezes por segundo o tempo todo, mesmo sem nada mudar.
  let ultimo = 0;
  (function laco(t) {
    if (!vivo) return;
    const movendo = !!anim || pivos.some(p => p.userData.movel.abertura !== p.userData.movel.alvo);
    if (anim) anim(); animarMoveis();
    const girou = ctl.update();
    if (girou || movendo || sujo > 0 || t - ultimo > 500) { render.render(cena, camera); ultimo = t; if (sujo > 0) sujo--; posicionarBaloes(); }
    requestAnimationFrame(laco);
  })(performance.now());
  render.domElement.addEventListener('pointerdown', pedir, { signal });
  render.domElement.addEventListener('pointerup', pedir, { signal });

  // câmera e portas de antes de escolher a peça: ao desmarcar, volta tudo para onde estava
  let antes = null;
  function guardarAntes() {
    if (antes) return;                            // trocando de uma peça para outra: mantém a vista original
    antes = { pos: camera.position.clone(), alvo: ctl.target.clone(), moveis: pivos.map(p => [p.userData.movel, p.userData.movel.alvo]) };
  }
  function voltarAntes() {
    if (!antes) return;
    voar(antes.pos, antes.alvo);
    for (const [m, alvo] of antes.moveis) m.alvo = alvo;
    if (antes.moveis.length) opcoes.aoMudarPortas?.(estadoPortas());
    antes = null;
  }

  const api = {
    vista, definirPinos, marcarNovo, balao,
    modoPeca() { modo = 'peca'; destacar(null); marcarNovo(null); opcoes.aoPassar?.(null); voltarAntes(); },
    modoPonto(codigo) {
      guardarAntes();
      modo = 'ponto';
      const ids = abrirPara(codigo);              // abre o que for preciso para alcançar a peça
      if (ids) { abrir(null, false); if (ids.length) abrir(ids, true); }
      destacar(codigo); focarPeca(codigo);
    },
    parar() { modo = 'parado'; },
    focarPonto(p) { if (p?.x == null) return; const v = new THREE.Vector3(p.x, p.y, p.z); const d = v.clone().sub(new THREE.Vector3(0, 0.55, 0)).normalize(); voar(v.clone().add(d.multiplyScalar(2.2)), v); },
    temPeca: codigo => pecas.some(m => m.userData.peca === codigo),
    // ponto padrão na superfície da peça (para quando a peça é escolhida na lista, sem tocar no carro): do centro da peça,
    // lança raios de fora para dentro e fica com o primeiro que acerta a própria peça, de preferência pelo lado de fora do carro
    pontoPadrao(codigo) {
      const malhas = pecas.filter(m => m.userData.peca === codigo); if (!malhas.length) return null;
      carro.updateMatrixWorld(true);
      const caixa = new THREE.Box3(); malhas.forEach(m => caixa.expandByObject(m));
      const c = caixa.getCenter(new THREE.Vector3());
      const fora = c.clone().sub(carro.localToWorld(new THREE.Vector3(0, 0.75, 0))).normalize();
      const dirs = [fora, ...[[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, -1], [0, -1, 0]].map(a => new THREE.Vector3(...a))];
      const rc = new THREE.Raycaster();
      for (const d of dirs) {
        rc.set(c.clone().add(d.clone().multiplyScalar(6)), d.clone().negate());
        const h = rc.intersectObjects(malhas, false)[0];
        if (h) { const l = pontoFechado(h.object, h.point); return { x: +l.x.toFixed(4), y: +l.y.toFixed(4), z: +l.z.toFixed(4) }; }
      }
      return null;
    },
    // portas e tampa: abrirPortas() alterna; abrirPortas(true/false) força
    abrirPortas(aberto) { const e = estadoPortas(); abrir(pivos.filter(p => ehPorta(p.userData.movel.id)).map(p => p.userData.movel.id), aberto ?? !e.portas); },
    abrirTampa(aberto) { const e = estadoPortas(); abrir(['TAMPA'], aberto ?? !e.tampa); },
    abrirCapo(aberto) { const e = estadoPortas(); abrir(['CAPO'], aberto ?? !e.capo); },
    estadoPortas,
    destruir() {
      if (!vivo) return;
      vivo = false; ro.disconnect(); ctl.dispose(); eventos.abort();
      // libera da placa de vídeo o que foi criado nesta visita (geometrias e pinos); o renderizador,
      // os shaders e as texturas do arquivo guardado ficam para a próxima visita
      cena.traverse(o => { o.geometry?.dispose(); if (o.isSprite) { o.material.map?.dispose(); o.material.dispose(); } });
      render.domElement.remove();
      if (ATIVO === api) ATIVO = null;
    },
  };
  // qualquer chamada da tela (vista, pinos, destaque, portas) pede um quadro novo
  for (const [k, f] of Object.entries(api)) if (typeof f === 'function' && k !== 'destruir') api[k] = (...a) => { const r = f(...a); pedir(); return r; };
  ATIVO = api;

  // carro de arquivo (.glb) chega depois: mostra aviso e, se falhar, usa o genérico
  if (ILUSTRATIVOS.has(opcoes.modelo)) {
    const aviso = document.createElement('div');
    aviso.className = 'aviso-ilustrativo'; aviso.textContent = 'Veículo meramente ilustrativo';
    if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
    container.appendChild(aviso);
  }
  const r = montar({ ...ctx, m: materiais(opcoes.cor) });
  if (r?.then) {
    const aviso = document.createElement('div');
    aviso.className = 'carregando'; aviso.textContent = 'Carregando o modelo 3D…';
    Object.assign(aviso.style, { position: 'absolute', left: '0', right: '0', top: '40%', textAlign: 'center', pointerEvents: 'none' });
    if (getComputedStyle(container).position === 'static') container.style.position = 'relative';
    container.appendChild(aviso);
    r.then(aplicarMedidas, e => {
      console.error('Modelo 3D não carregou, usando o carro genérico', e);
      aplicarMedidas(montarGenerico({ ...ctx, m: materiais(opcoes.cor) }));
    }).finally(() => {
      aviso.remove(); pedir();
      definirPinos(ultimosPinos);                 // recoloca os pinos (alguns passam a seguir as portas)
      if (selecionada) api.modoPonto(selecionada);
      opcoes.aoCarregar?.(api);
    });
  } else { aplicarMedidas(r); queueMicrotask(() => opcoes.aoCarregar?.(api)); }

  return api;
}

/* materiais comuns a todos os modelos */
export function materiais(cor) {
  return {
    tinta: new THREE.MeshStandardMaterial({ color: COR_TINTA[cor] ?? 0xc9ced6, metalness: 0.45, roughness: 0.32 }),
    corpo: new THREE.MeshStandardMaterial({ color: 0x2a2f37, metalness: 0.2, roughness: 0.7 }),
    vidro: new THREE.MeshStandardMaterial({ color: 0x23344a, metalness: 0.6, roughness: 0.15, transparent: true, opacity: 0.88 }),
    plast: new THREE.MeshStandardMaterial({ color: 0x3a3f47, roughness: 0.8 }),
    pneu: new THREE.MeshStandardMaterial({ color: 0x1a1c20, roughness: 0.9 }),
    aro: new THREE.MeshStandardMaterial({ color: 0xb8bec7, metalness: 0.8, roughness: 0.3 }),
    farol: new THREE.MeshStandardMaterial({ color: 0xe9f1ff, emissive: 0x6d86a8, emissiveIntensity: 0.4, metalness: 0.5, roughness: 0.2 }),
    lant: new THREE.MeshStandardMaterial({ color: 0xb3121b, emissive: 0x5a0a0e, emissiveIntensity: 0.5, roughness: 0.3 }),
  };
}

/* registro das malhas: add() cria peça clicável (com código) ou parte fixa; enfeite() pertence a uma peça */
export function registro(carro) {
  const pecas = [];
  const guardaBase = m => { m.userData.base = { transparent: m.material.transparent, opacity: m.material.opacity, emissive: m.material.emissive.getHex(), ei: m.material.emissiveIntensity }; };
  const add = (geo, mat, peca, nome) => {
    const m = new THREE.Mesh(geo, peca ? mat.clone() : mat);
    if (peca) { m.userData.peca = peca; m.userData.nome = nome || peca; guardaBase(m); pecas.push(m); }
    carro.add(m); return m;
  };
  const enfeite = (geo, mat, dona) => {
    const m = new THREE.Mesh(geo, mat.clone());
    m.userData.alvo = dona; guardaBase(m);
    carro.add(m); return m;
  };
  // registra uma malha já pronta (carro de arquivo .glb): peça clicável, ou parte fixa se peca for null
  const marcar = (m, peca, nome) => {
    guardaBase(m);
    if (peca) { m.userData.peca = peca; m.userData.nome = nome || peca; pecas.push(m); }
  };
  return { pecas, add, enfeite, marcar };
}
