// TIGGO 8 (modelo T18) a partir do arquivo modelos3d/tiggo8/tiggo8.fbx.
// No arquivo, a frente aponta para +z e o lado RH para -x: girando 90° fica no padrão do sistema
// (x para a frente, centro do carro em 0; y para cima, chão em 0; z para o lado RH).
// Referências: carro de -2,36 a +2,34; portas dianteiras de x -0,18 a 1,03, traseiras de -1,19 a -0,02;
// 3 fileiras de bancos (7 lugares); o porta-malas fica atrás da 3ª fileira (x < -1,93).
// O arquivo vem dividido em partes soltas (capô, para-lamas, bancos, volante...): a classificação
// usa a parte inteira (comp) sempre que ela é pequena, para os cortes não passarem no meio de uma peça.
// Partes móveis: portas (mesh_17 a mesh_20), tampa traseira (mesh_0) e o capô (parte solta da pintura).
import * as THREE from 'three';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { montarGLB } from './carro_glb.js';
import { montarCofreUNIT, PECAS_COFRE } from './cofre_unit.js';
import { PINTURA } from './carro_unit.js';

const URL_MODELO = '/static/audit3d/modelos3d/tiggo8/tiggo8.fbx';
export const PORTAS = ['PT FR LH', 'PT RR LH', 'PT FR RH', 'PT RR RH'];
export const INTERNAS = new Set(['PAINEL DE INSTRUMENTOS', 'CONSOLE CENTRAL', 'VOLANTE', 'BANCO DIANTEIRO', 'BANCO TRASEIRO', 'FORRO DE TETO', 'FORRO DE PORTA', 'CARPETE']);
export const PORTA_MALAS = new Set(['CARPETE PORTA-MALAS', 'FORRO LATERAL PORTA-MALAS']);
const PORTA_DO_GRUPO = { 17: 'PT FR RH', 18: 'PT FR LH', 19: 'PT RR RH', 20: 'PT RR LH' };
const INTERIOR = /^(mesh_5|mesh_12|polySurface927)/;

const grupoDe = nome => (nome.match(/^mesh_(\d+)/) || [])[1];
const tamanho = c => { const t = c.caixa.getSize(new THREE.Vector3()); return Math.max(t.x, t.y, t.z); };

// peças internas: pela parte inteira quando ela é pequena (banco, volante), senão pelo triângulo
function interna(p, comp) {
  const grande = !comp || tamanho(comp) > 1.0;
  const { x, y, z } = grande ? p : comp.centro, az = Math.abs(z);
  // porta-malas: atrás da 3ª fileira (também as partes largas que ficam inteiras ali, como a tampa do assoalho)
  if (x < -1.93 || (comp && comp.caixa.max.x < -1.79)) return y < 0.85 ? 'CARPETE PORTA-MALAS' : 'FORRO LATERAL PORTA-MALAS';
  if (y > 1.52) return 'FORRO DE TETO';
  // volante: na frente do motorista (LH)
  if (!grande && tamanho(comp) < 0.5 && x > 0.35 && x < 0.7 && z < -0.1 && y > 0.85) return 'VOLANTE';
  if (y < 0.56 && x < 0.9) return 'CARPETE';
  if (x > 0.55) return 'PAINEL DE INSTRUMENTOS';
  // a casca do interior (laterais, colunas) e as partes altas e finas (cintos, acabamento de colunas) ficam de fora
  if (grande || comp.caixa.max.y - comp.caixa.min.y > 0.68) return null;
  if (az > 0.66) return null;
  if (az < 0.16 && x > -0.4 && y < 1.0) return 'CONSOLE CENTRAL';
  return x > -0.42 ? 'BANCO DIANTEIRO' : 'BANCO TRASEIRO';                 // 2ª e 3ª fileiras
}

export function classificarT18(p, { mat, nome }, comp) {
  const { x, y, z } = p, az = Math.abs(z), lado = z > 0 ? 'RH' : 'LH';
  const g = grupoDe(nome);

  if (mat.startsWith('tire') || mat.startsWith('rim')) return `RODA ${x > 0 ? 'FR' : 'RR'} ${lado}`;

  // portas: tudo o que abre com a porta; o lado de dentro é o forro; o retrovisor fica na dianteira
  const porta = PORTA_DO_GRUPO[g];
  if (porta) {
    if (porta.startsWith('PT FR') && x > 0.55 && y > 1.1 && az > 0.84) return `RETROVISOR ${lado}`;
    // forro: o lado de dentro, até a linha da cintura (acima dela é a moldura da janela, parte da porta)
    if (mat !== 'CarPaint' && mat !== 'windows' && az < 0.80 && y < 1.15) return 'FORRO DE PORTA';
    return porta;
  }

  // tampa traseira: lanternas da tampa, vigia, spoiler no alto e a tampa
  if (g === '0') {
    if (['glass_light', 'red', 'blue'].includes(mat)) return `LANTERNA ${lado}`;
    if (mat === 'windows' || nome === 'mesh_0_2') return 'VIGIA';
    if (mat === 'Plasatic' && y > 1.56) return 'SPL';
    return 'TPM';
  }

  // carroceria pintada: cada parte solta é uma peça
  if (nome === 'polySurface4022' && comp) {
    const b = comp.caixa;
    if (b.min.y > 1.5) return 'TETO';                                      // teto e antena
    if (b.min.x > 1.0 && b.min.y > 0.9) return 'CAPO';
    if (b.min.x > 1.5) return 'PCH FR';
    if (b.max.x < -1.5) return 'PCH RR';
    if (b.min.x > 0.8) return `PRL ${lado}`;
    // laterais: lateral traseira atrás das portas; colunas e calhas entre elas
    if (x < -1.19) return `LAT ${lado}`;
    if (y > 1.5) return 'TETO';
    return null;
  }

  // teto solar, molduras e barras do teto
  if (mat === 'd_glass' || g === '1' || nome === 'polySurface4201') return 'TETO';

  // vidros fixos: para-brisa e vidros laterais atrás das portas
  if (mat === 'windows') return x > 0.5 ? 'PARA-BRISA' : x < -1.19 ? `LAT ${lado}` : null;

  // faróis e lanternas (lentes, carcaças e máscaras)
  if (mat === 'glass_light' || g === '11' || g === '13') {
    if (x > 0) return az > 0.3 ? `FAROL ${lado}` : 'PCH FR';
    return `LANTERNA ${lado}`;
  }

  // interior
  if (INTERIOR.test(nome)) {
    if (mat === 'mirror') return null;                                     // retrovisor interno
    return interna(p, comp);
  }

  // frisos cromados: barras do teto, molduras das janelas
  if (mat === 'Chrome_AO' && y > 1.0 && x < 1.9) return y > 1.5 ? 'TETO' : x < -1.19 ? `LAT ${lado}` : null;

  // frente e traseira: grade, para-choques, placas, difusor
  if (x > 1.6) return 'PCH FR';
  if (x < -1.55 && y < 1.05) return 'PCH RR';

  // revestimentos plásticos das caixas de roda e soleiras
  if (nome.startsWith('mesh_3') || nome.startsWith('mesh_8')) {
    if (y < 0.5 && x > -1.2 && x < 0.9) return `SLR ${lado}`;
    if (x > 0.85) return `PRL ${lado}`;
    if (x < -1.15) return `LAT ${lado}`;
    return az > 0.85 ? (x > -0.1 ? `PT FR ${lado}` : `PT RR ${lado}`) : null;
  }
  return null;                                                              // assoalho, chassi
}

// partes móveis: portas e tampa pelos grupos do arquivo; o capô é escolhido por peça (é parte da pintura)
export function moveisT18(lista) {
  const mapa = new Map();
  for (const { malha, info } of lista) {
    const g = grupoDe(info.nome);
    if (PORTA_DO_GRUPO[g]) mapa.set(malha, PORTA_DO_GRUPO[g]);
    else if (g === '0') mapa.set(malha, 'TAMPA');
  }
  return mapa;
}
const movelPecaT18 = (cod, movel) => cod === 'CAPO' ? 'CAPO' : movel;

export function dobradicaT18(id, caixa) {
  if (id === 'TAMPA') return { pos: [caixa.max.x - 0.03, caixa.max.y - 0.03, 0], eixo: 'z', angulo: -1.25 };
  if (id === 'CAPO') return { pos: [caixa.min.x + 0.03, caixa.max.y - 0.02, 0], eixo: 'z', angulo: 1.05 };
  const lh = id.endsWith('LH');
  return { pos: [caixa.max.x - 0.02, (caixa.min.y + caixa.max.y) / 2, lh ? -0.92 : 0.92], eixo: 'y', angulo: lh ? -1.22 : 1.22 };
}

export function abrirParaT18(codigo) {
  if (INTERNAS.has(codigo)) return PORTAS;
  if (PORTA_MALAS.has(codigo)) return ['TAMPA'];
  if (PECAS_COFRE.has(codigo)) return ['CAPO'];
  if (/^(PT (FR|RR)|TPM|VIGIA|SPL|RETROVISOR)/.test(codigo)) return [];
  return null;
}

// materiais do .fbx (Phong simples, pintura quase preta) trocados por materiais realistas
function materialT18(orig, cor) {
  const n = orig.name, mapa = orig.map || null;
  const P = (o) => { const m = new THREE.MeshPhysicalMaterial(o); m.name = n; return m; };
  if (n === 'CarPaint') {
    const t = PINTURA[cor] || PINTURA.GRB;
    return P({ color: t.cor, roughness: t.rugosidade, metalness: t.metal, clearcoat: t.verniz, clearcoatRoughness: 0.05, specularIntensity: t.brilho, envMapIntensity: t.reflexo });
  }
  const tipos = {
    Plasatic: { color: 0x1c1d20, roughness: 0.8 },
    plastic_S: { color: 0x101114, roughness: 0.3, clearcoat: 0.5 },
    chssis: { color: 0x0b0b0c, roughness: 0.9 },
    Chrome_AO: { color: 0xdedede, metalness: 0.95, roughness: 0.22, map: mapa },
    AO_CHR: { color: 0xdedede, metalness: 0.95, roughness: 0.22, map: mapa },
    chrome: { color: 0xd8d8d8, metalness: 1.0, roughness: 0.18 },
    metal: { color: 0x3c3e42, metalness: 0.6, roughness: 0.4 },
    metal_AO: { color: 0x9a9da2, metalness: 0.6, roughness: 0.4, map: mapa },
    mirror: { color: 0xe8e8e8, metalness: 1.0, roughness: 0.04 },
    windows: { color: 0x1d2a36, metalness: 0.2, roughness: 0.05, transparent: true, opacity: 0.45 },
    d_glass: { color: 0x10161c, metalness: 0.3, roughness: 0.05, transparent: true, opacity: 0.6 },
    glass_light: { color: 0xeef3f8, roughness: 0.05, transparent: true, opacity: 0.35 },
    red: { color: 0xa3121b, roughness: 0.3, emissive: 0x3a0306 },
    blue: { color: 0x0d5866, roughness: 0.4 },
    Texture_Map: { color: 0xffffff, roughness: 0.6, map: mapa },
    tire_1: { color: 0x8a8a8a, roughness: 0.9, map: mapa, alphaTest: 0.5 },   // letras do pneu: o fundo é transparente no alfa da imagem
    tire_2: { color: 0x2b2b2b, roughness: 0.95, map: mapa, bumpMap: orig.bumpMap || null },
    rim_black: { color: 0x2a2b2e, metalness: 0.5, roughness: 0.4, map: mapa },
    rim_chrome: { color: 0xe0e0e0, metalness: 1.0, roughness: 0.2, map: mapa },
    rim_Metaal: { color: 0xa0a3a8, metalness: 0.8, roughness: 0.3, map: mapa },
  };
  return P(tipos[n] || { color: orig.color?.getHex() ?? 0x777777, roughness: 0.6, map: mapa });
}

export function montarT18({ carro, marcar, cor, carregar }) {   // carregar: só para testes fora do navegador
  return montarGLB({
    carro, marcar,
    url: URL_MODELO,
    carregar: carregar || (() => new FBXLoader().loadAsync(URL_MODELO).then(scene => ({ scene }))),
    girarY: Math.PI / 2,
    porComponente: true,
    classificar: classificarT18,
    moveis: moveisT18,
    movelPeca: movelPecaT18,
    dobradica: dobradicaT18,
    converterMaterial: orig => materialT18(orig, cor),
  }).then(r => {
    // capô e portas abertos mostram o lado de dentro das chapas
    for (const p of r.pivos) p.traverse(o => { if (o.isMesh) { o.material.side = THREE.DoubleSide; o.material.needsUpdate = true; } });
    // placas: o arquivo traz a textura de placa chinesa (verde); fica uma placa lisa clara
    carro.traverse(o => {
      if (o.isMesh && /^(polySurface2628|mesh_0_5)\b/.test(o.name)) {
        o.material = o.material.clone(); o.material.map = null; o.material.color.setHex(0xeef0f2); o.material.needsUpdate = true;
      }
    });
    // o arquivo não tem nada embaixo do capô: o mesmo cofre do UNI-T, encaixado neste vão
    // (sem a grade do torpedo, que aqui ficaria aparecendo atrás do capô)
    montarCofreUNIT({ carro, marcar, ajuste: { dx: 0, dy: 0.05, ez: 0.92, semTorpedo: true } });
    return { ...r, abrirPara: abrirParaT18, internas: new Set([...INTERNAS, ...PORTA_MALAS]), cofre: PECAS_COFRE };
  });
}
