// Changan UNI-K (modelos3d/unik.glb), usado como carro genérico para o CS55 Plus (C655), o CS75 Plus (C928) e o
// TIGGO 5X (T19).
// A tela avisa que o veículo é meramente ilustrativo (ILUSTRATIVOS, no carro3d.js).
// O arquivo vem de um configurador 3D: frente para -x e lado LH para +z, então gira 180° para o padrão do
// sistema (x para a frente, y para cima, z para o lado RH). Medidas em metros já no padrão do sistema:
// eixos em x = +1,42 (dianteiro) e -1,46 (traseiro), carro de -2,43 a +2,42.
// Partes móveis: portas (grupos Door_F/Door_B; o lado LH fica no grupo L e o RH, espelhado, no L2),
// tampa traseira (Wei_ani) e capô (a única peça larga de pintura sobre a frente). O arquivo não tem motor:
// entra o cofre do motor do UNI-T (modelos3d/motor_unit.glb, os grupos *_root copiados do unit.glb já na
// posição do UNI-T no sistema), um pouco mais para a frente, com as mesmas peças (cofre() em carro_unit.js).
// A placa do arquivo tem "UNI-K" escrito: a textura é trocada por uma igual, sem a escrita.
import * as THREE from 'three';
import { montarGLB, carregarGuardado } from './carro_glb.js';
import { PECAS_COFRE } from './cofre_unit.js';
import { PINTURA, cofre, dobradicaUNIT, abrirParaUNIT, INTERNAS, PORTA_MALAS } from './carro_unit.js';

const URL_MODELO = '/static/audit3d/modelos3d/unik.glb';
const URL_MOTOR = '/static/audit3d/modelos3d/motor_unit.glb';
const AJUSTE_MOTOR = 0.105;            // o vão do UNI-K fica um pouco mais à frente que o do UNI-T
const PECA_COFRE = /^(BAT|ELE|ENG|TRN|COOL|BRK|AIR|AUX)_/;
const LUZES = /^(trans_white|trans_red|trans_side|A4_light_back)/;
const fora = b => Math.max(Math.abs(b.min.z), Math.abs(b.max.z));
const ehPintura = mat => mat.startsWith('P5');

const ehCapo = ({ mat, grupo, caixa }) => ehPintura(mat) && grupo === 'EXT_M' && caixa.max.z - caixa.min.z > 1.4
  && caixa.min.x > 1.0 && caixa.min.y > 0.95;

// interior: os objetos do grupo INT_low_m têm nome por parte
function interna(nome, { x, y }) {
  if (/^B1_1/.test(nome)) return 'VOLANTE';
  if (/^B1_2/.test(nome) || nome === 'B4') return 'PAINEL DE INSTRUMENTOS';
  if (/^B1_3/.test(nome)) return 'CONSOLE CENTRAL';
  if (/^B2_1/.test(nome)) return x < -1.0 ? 'CARPETE PORTA-MALAS' : 'CARPETE';
  if (/^B2_[23]/.test(nome)) return 'FORRO DE TETO';
  if (/^B2_4/.test(nome)) return y > 1.40 ? 'FORRO DE TETO' : null;        // acabamento das colunas
  if (/^B2_5/.test(nome)) return y < 0.75 ? 'CARPETE PORTA-MALAS' : 'FORRO LATERAL PORTA-MALAS';
  if (/^B3/.test(nome)) return x > -0.55 ? 'BANCO DIANTEIRO' : 'BANCO TRASEIRO';
  return null;                                                              // cintos e fundos
}

export function classificarUNIK(p, { mat, nome = '', grupo, caixa, movel }) {
  const { x, y, z } = p, az = Math.abs(z), lado = z > 0 ? 'RH' : 'LH';
  const pintura = ehPintura(mat);

  if (grupo === 'Tire') return `RODA ${x > 0 ? 'FR' : 'RR'} ${lado}`;
  if (grupo === 'INT_low_m') return interna(nome, p);

  // portas: o retrovisor vai preso à porta dianteira; o forro é a parte de dentro
  if (movel?.startsWith('PT')) {
    if (mat.startsWith('B4')) return 'FORRO DE PORTA';
    if (x > 0.5 && y > 1.18 && az > 0.95) return `RETROVISOR ${lado}`;
    if (mat === 'A2_plastic_m' && fora(caixa) < 0.91 && caixa.max.y < 1.2) return 'FORRO DE PORTA';
    return movel;
  }
  // tampa traseira: lanternas nas pontas, vigia, aerofólio no alto
  if (movel === 'TAMPA') {
    if (mat.startsWith('A4_light_back_red_up')) return 'SPL';            // luz de freio no aerofólio
    if (LUZES.test(mat) || mat === 'chrome_m') return az > 0.2 ? `LANTERNA ${lado}` : 'TPM';
    if (mat.startsWith('window')) return 'VIGIA';
    if (pintura && y > 1.46) return 'SPL';
    return 'TPM';
  }
  if (movel === 'CAPO') return 'CAPO';

  if (mat === 'black_m' || mat.startsWith('A3_wisper')) return null;      // fundos, vãos e palhetas
  if (mat === 'window_m') return x > 0 ? 'PARA-BRISA' : `LAT ${lado}`;
  if (mat.startsWith('window_dark')) return y > 1.6 && x > -0.6 ? 'TETO' : `LAT ${lado}`;   // teto solar
  if (LUZES.test(mat)) {
    if (az < 0.2) return x > 0 ? 'PCH FR' : 'PCH RR';                       // luz central (neblina e ré)
    return x > 0 ? `FAROL ${lado}` : `LANTERNA ${lado}`;
  }

  // peças inteiras pela posição do objeto
  if (pintura && caixa.max.z - caixa.min.z > 1.0 && caixa.min.y > 1.4) return 'TETO';
  if (caixa.min.x > 1.55) return 'PCH FR';                                   // para-choque, grade e emblema
  if (caixa.max.x < -1.70 && caixa.min.y < 1.0) return 'PCH RR';

  // o resto da carroceria por região
  if (y > 1.55 && x < 0.5 && x > -1.75 && az < 0.75) return 'TETO';        // teto e barras
  if (x > 1.64 && y < 0.95 && az < 0.72) return 'PCH FR';
  if (x > 0.85 && y > 0.95 && az < 0.72) return null;                      // grade do torpedo
  if (x > 0.85) return y < 0.3 ? null : `PRL ${lado}`;
  if (x < -1.75 && y < 1.1) return 'PCH RR';
  if (y < 0.47 && x > -1.30) return az > 0.8 ? `SLR ${lado}` : null;
  if (x < -1.28) return `LAT ${lado}`;
  if (y > 1.5) return az > 0.5 ? 'TETO' : null;
  // vão das portas: batentes e flanges ficam no carro e não são a porta
  if (az < 0.86) return null;
  return x > -0.2 ? `PT FR ${lado}` : `PT RR ${lado}`;
}

export function moveisUNIK(lista) {
  const mapa = new Map();
  for (const { malha, info } of lista) {
    const lado = (info.caixa.min.z + info.caixa.max.z) / 2 > 0 ? 'RH' : 'LH';
    if (info.pais.some(n => /^(Door_F_ani|F2?_ani)/.test(n))) mapa.set(malha, 'PT FR ' + lado);
    else if (info.pais.some(n => /^(Door_B_ani|B2?_ani)/.test(n))) mapa.set(malha, 'PT RR ' + lado);
    else if (info.grupo.startsWith('Wei_ani')) mapa.set(malha, 'TAMPA');
    else if (ehCapo(info)) mapa.set(malha, 'CAPO');
  }
  return mapa;
}

// portas giram na borda da frente, um pouco para fora da lataria (ela vai a |z| 0,97)
function dobradicaUNIK(id, caixa) {
  const d = dobradicaUNIT(id, caixa);
  if (id.startsWith('PT')) d.pos[2] = id.endsWith('LH') ? -0.95 : 0.95;
  return d;
}

// placa sem a escrita: faixa azul e fundo prateado escovado, na mesma posição da textura original (1024 px)
let PLACA = null;
function placaSemNome() {
  if (PLACA) return PLACA;
  const c = document.createElement('canvas'); c.width = c.height = 1024;
  const g = c.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, 1024, 1024);
  const prata = g.createLinearGradient(160, 20, 1004, 324);
  prata.addColorStop(0, '#f2f3f4'); prata.addColorStop(0.45, '#c9cdd1'); prata.addColorStop(1, '#8f959b');
  g.fillStyle = prata; g.beginPath(); g.roundRect(18, 18, 988, 306, 8); g.fill();
  g.fillStyle = '#033f91'; g.beginPath(); g.roundRect(18, 18, 146, 306, [8, 0, 0, 8]); g.fill();
  PLACA = new THREE.CanvasTexture(c);
  PLACA.flipY = false; PLACA.colorSpace = THREE.SRGBColorSpace;   // como as texturas do .glb
  return PLACA;
}

// cofre do motor do UNI-T: cada malha vira a peça do grupo dela (motor, bateria, chicote, reservatórios)
async function montarMotor(carro, marcar, tinta) {
  const { scene } = await carregarGuardado(URL_MOTOR);
  scene.position.x += AJUSTE_MOTOR;
  carro.add(scene);
  const cache = new Map();
  scene.traverse(m => {
    if (!m.isMesh) return;
    let raiz = ''; for (let o = m.parent; o; o = o.parent) if (o.name?.endsWith('_root')) { raiz = o.name; break; }
    const nome = [m.name, m.parent?.name].find(n => PECA_COFRE.test(n || '')) || '';
    const cod = cofre(raiz, nome);
    const k = m.material.uuid + '|' + cod;      // um material por peça, para o destaque
    if (!cache.has(k)) {
      const mt = m.material.clone();
      if (tinta && mt.name === 'bay_body_paint_unit') { mt.color.setHex(tinta.cor); mt.roughness = tinta.rugosidade; mt.metalness = tinta.metal; }   // torres
      cache.set(k, mt);
    }
    m.material = cache.get(k);
    marcar(m, cod || null);
  });
}

function montar() {
  return ({ carro, marcar, cor, carregar }) => {      // carregar: só para testes fora do navegador
    const tinta = PINTURA[cor] || null;
    return montarGLB({
      carro, marcar,
      url: URL_MODELO, carregar,
      girarY: Math.PI,
      classificar: classificarUNIK,
      moveis: moveisUNIK,
      dobradica: dobradicaUNIK,
      // marcadores do configurador e as hastes da tampa (ficariam paradas com a tampa aberta)
      ocultar: o => /hot/i.test(o.name) || o.name === 'W_ani',
      ajustarMaterial: mt => {
        if (mt.name === 'CP_m') { mt.map = placaSemNome(); mt.needsUpdate = true; return; }
        if (!tinta || !ehPintura(mt.name)) return;
        mt.color.setHex(tinta.cor); mt.map = null;
        mt.roughness = tinta.rugosidade; mt.metalness = tinta.metal;
        if ('clearcoat' in mt) { mt.clearcoat = tinta.verniz; mt.clearcoatRoughness = 0.05; }
        if ('specularIntensity' in mt) { mt.specularIntensity = tinta.brilho; mt.specularColor?.setHex(0xffffff); }
        mt.envMapIntensity = tinta.reflexo;
        mt.needsUpdate = true;
      },
    }).then(async r => {
      // o capô aberto mostra o lado de baixo: a pintura do arquivo só tem a face de cima
      r.pivos.find(p => p.userData.movel.id === 'CAPO')?.traverse(o => { if (o.isMesh) { o.material.side = THREE.DoubleSide; o.material.needsUpdate = true; } });
      await montarMotor(carro, marcar, tinta);
      return { ...r, abrirPara: abrirParaUNIT, internas: new Set([...INTERNAS, ...PORTA_MALAS]), cofre: PECAS_COFRE };
    });
  };
}

export const montarC655 = montar();
export const montarC928 = montar();
export const montarT19 = montar();
