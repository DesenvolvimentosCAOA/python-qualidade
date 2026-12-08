// UNI-T (modelo S202) a partir do arquivo modelos3d/unit.glb.
// No arquivo, a frente aponta para -x e o lado LH para +z: girando 180° fica no padrão do sistema.
// As regras abaixo dizem a que peça do catálogo pertence cada triângulo, em metros, já no padrão
// do sistema (x para a frente, centro do carro em 0; y para cima, chão em 0; z para o lado RH).
// Referências do modelo: eixos em x = +1,32 (dianteiro) e -1,38 (traseiro), carro de -2,29 a +2,29.
// Partes móveis: as 4 portas (grupos DOORF/DOORB no lado LH e as cópias espelhadas no grupo R)
// e a tampa traseira (grupo WGG).
import * as THREE from 'three';
import { montarGLB } from './carro_glb.js';
import { PECAS_COFRE } from './cofre_unit.js';

const URL_MODELO = '/static/audit3d/modelos3d/unit.glb';
const LUZES = new Set(['trans_white_m', 'trans_red_m', 'T4_led_red_m', 'T4_led_m', 'T4_led_m (no uv1)', 'T4_LIGHT_silver_m']);
const MAT_INTERNO = /^(T3_black_ref|T4_plastic|T4_carbon|T4_silver|T4_color)/;
export const PORTAS = ['PT FR LH', 'PT RR LH', 'PT FR RH', 'PT RR RH'];
export const INTERNAS = new Set(['PAINEL DE INSTRUMENTOS', 'CONSOLE CENTRAL', 'VOLANTE', 'BANCO DIANTEIRO', 'BANCO TRASEIRO', 'FORRO DE TETO', 'FORRO DE PORTA', 'CARPETE']);
export const PORTA_MALAS = new Set(['CARPETE PORTA-MALAS', 'FORRO LATERAL PORTA-MALAS']);

// capô: a única peça larga de pintura sobre a frente
const ehCapo = ({ mat, caixa }) => mat.startsWith('T1_car_paint') && caixa.max.z - caixa.min.z > 1.0
  && (caixa.min.x + caixa.max.x) / 2 > 0.9 && caixa.min.y > 0.8;

// peças internas por posição (dentro da cabine e do porta-malas)
function interna({ x, y, z }, caixa) {
  const az = Math.abs(z);
  if (x < -1.38) return y < 0.78 ? 'CARPETE PORTA-MALAS' : 'FORRO LATERAL PORTA-MALAS';
  if (y > 1.30) return 'FORRO DE TETO';
  // volante: as peças pequenas na frente do motorista (LH)
  const t = caixa.getSize(caixa.min.clone());
  if (Math.max(t.x, t.y, t.z) < 0.5 && caixa.min.x > 0.25 && caixa.max.x < 0.75 && caixa.max.z < -0.1 && caixa.min.z > -0.65) return 'VOLANTE';
  if (y < 0.50 && x < 0.80) return 'CARPETE';
  if (x > 0.30) return 'PAINEL DE INSTRUMENTOS';
  if (az > 0.64) return null;                                              // acabamento de colunas
  if (az < 0.17 && x > -0.45 && y < 0.98) return 'CONSOLE CENTRAL';
  return x > -0.55 ? 'BANCO DIANTEIRO' : 'BANCO TRASEIRO';
}

// cofre do motor. Sem peça no catálogo (não clicáveis): radiador e ventoinha, servo e tubos de freio,
// parede de fogo, torres, escudo térmico e capas (AUXILIARY_COMPONENTS)
const RESERVATORIOS = /^(ENG_reservatorio|COOL_(reservatorio|tampa|liquido|fluido)|BRK_(reservatorio|tampa|fluido))/;
export function cofre(grupo, nome) {
  if (grupo.startsWith('BATTERY')) return /^BAT_cabos/.test(nome) ? 'CHICOTE ELÉTRICO' : 'BATERIA';
  if (grupo.startsWith('ELECTRICAL') || /^ENG_conectores/.test(nome)) return 'CHICOTE ELÉTRICO';
  if (RESERVATORIOS.test(nome)) return 'RESERVATÓRIOS';
  if (grupo.startsWith('ENGINE') || grupo.startsWith('AIR_INTAKE')) return 'MOTOR';
  if (/^COOL_(mangueira|linhas)/.test(nome)) return 'MOTOR';
  return null;
}

export function classificarUNIT(p, { mat, nome = '', grupo, caixa, movel }) {
  const { x, y, z } = p, az = Math.abs(z), lado = z > 0 ? 'RH' : 'LH';
  const larga = caixa.max.z - caixa.min.z > 1.0;          // peça que vai de um lado ao outro do carro
  const cx = (caixa.min.x + caixa.max.x) / 2;
  const pintura = mat.startsWith('T1_car_paint');

  // cofre do arquivo (grupos *_root): a peça sai do grupo e do nome
  if (grupo.endsWith('_root')) return cofre(grupo, nome);
  if (grupo.startsWith('WHEELS')) return `RODA ${x > 0 ? 'FR' : 'RR'} ${lado}`;
  if (x > 0.42 && x < 0.82 && y > 0.98 && y < 1.28 && az > 0.80) return `RETROVISOR ${lado}`;

  // molduras pretas do para-brisa e do teto solar
  if (grupo.startsWith('M_BU')) return cx > 0.25 ? 'PARA-BRISA' : 'TETO';

  // vidros
  if (mat === 'window_m') {
    if (larga) return y > 1.44 && caixa.min.y > 1.40 ? 'TETO' : (x > 0 ? 'PARA-BRISA' : 'VIGIA');
    return x > -0.27 ? `PT FR ${lado}` : x > -1.28 ? `PT RR ${lado}` : `LAT ${lado}`;
  }

  // faróis e lanternas (lentes e LEDs); a luz central traseira fica no para-choque
  if (LUZES.has(mat)) {
    if (az < 0.2) return x > 0 ? 'PCH FR' : 'PCH RR';
    return x > 0 ? `FAROL ${lado}` : `LANTERNA ${lado}`;
  }

  // portas: tudo o que abre com a porta; o acabamento interno é o forro de porta
  if (movel?.startsWith('PT')) return mat.startsWith('T2_INT') ? 'FORRO DE PORTA' : movel;
  // tampa traseira: o spoiler fica no alto, o resto é a tampa
  if (movel === 'TAMPA') return y > 1.40 ? 'SPL' : 'TPM';

  // portinhola: pecinha de pintura separada na lateral traseira LH
  if (pintura && caixa.max.x - caixa.min.x < 0.3 && cx > -1.70 && cx < -1.40
      && caixa.min.y > 0.88 && caixa.max.y < 1.12 && caixa.max.z < -0.80) return 'PORTINHOLA';

  if (ehCapo({ mat, caixa })) return 'CAPO';

  if (mat === 'black_m') return null;                                                // planos de fundo e vãos

  // interior: acabamento interno, ou plásticos e molduras dentro da cabine e do porta-malas
  if (mat.startsWith('T2_INT')) return interna(p, caixa);
  if (MAT_INTERNO.test(mat) && az < 0.62 && y > 0.35 && y < 1.50 && x > -2.12 && x < 0.95) return interna(p, caixa);

  // carroceria por região
  if (y > 1.38) return x < -1.55 ? 'SPL' : 'TETO';
  if (x > 1.70 && y < 0.93) return 'PCH FR';
  if (x > 1.60 && az < 0.75 && y < 0.93) return 'PCH FR';
  // capô: só a pintura sobre o cofre; palhetas, grade do torpedo e bordas dos para-lamas não abrem com ele
  if (x > 0.9 && y >= 0.83 && az < 0.72) {
    if (!pintura) return null;
    if (x > 1.04 && az < 0.70) return 'CAPO';
  }
  if (x < -1.60) return y < 0.74 ? 'PCH RR' : az < 0.70 ? 'TPM' : `LAT ${lado}`;
  if (y < 0.47 && x > -1.30 && x < 0.84) return `SLR ${lado}`;
  if (x > 0.80) return `PRL ${lado}`;
  if (x < -1.28) return `LAT ${lado}`;
  // vão das portas: o que é fixo e fica para dentro (batentes, flanges) aparece com a porta aberta
  // e não é a porta; só a face externa da coluna conta como porta
  if (az < 0.86) return null;
  return x > -0.27 ? `PT FR ${lado}` : `PT RR ${lado}`;
}

// partes móveis: portas LH pelos grupos DOORF/DOORB; portas RH são as cópias espelhadas (mesma
// caixa com z invertido e mesmo material) dentro do grupo R; a tampa traseira é o grupo WGG
const perto = (a, b) => Math.abs(a - b) < 0.012;
const espelhada = (a, b) => perto(a.min.x, b.min.x) && perto(a.max.x, b.max.x) && perto(a.min.y, b.min.y)
  && perto(a.max.y, b.max.y) && perto(a.min.z, -b.max.z) && perto(a.max.z, -b.min.z);

export function moveisUNIT(lista) {
  const mapa = new Map(), lh = [];
  for (const { malha, info } of lista) {
    if (/^DOOR[FB]$/.test(info.grupo)) {
      const id = info.grupo === 'DOORF' ? 'PT FR' : 'PT RR';
      mapa.set(malha, id + ' LH'); lh.push({ id, caixa: info.caixa, mat: info.mat });
    } else if (info.grupo === 'WGG') mapa.set(malha, 'TAMPA');
    else if (ehCapo(info)) mapa.set(malha, 'CAPO');
  }
  const doR = lista.filter(({ info }) => info.grupo === 'R');
  const usadas = new Set();
  // o arquivo tem cópias de material com sufixo "_副本" ("cópia"): compara pelo nome base
  const base = m => m.replace(/(_副本)+$/, '');
  for (const d of lh) {
    let par = doR.find(({ malha, info }) => !usadas.has(malha) && base(info.mat) === base(d.mat) && espelhada(d.caixa, info.caixa));
    // forro do lado do motorista não é espelho exato do passageiro: aceita a peça do R que mais se sobrepõe
    if (!par) {
      let melhor = 0.6;
      for (const r of doR) {
        if (usadas.has(r.malha) || base(r.info.mat) !== base(d.mat)) continue;
        const s = sobreposicao(d.caixa, r.info.caixa);
        if (s > melhor) { melhor = s; par = r; }
      }
    }
    if (par) { usadas.add(par.malha); mapa.set(par.malha, d.id + ' RH'); }
  }
  return mapa;
}

// sobreposição (0 a 1) entre a caixa de uma peça LH e a caixa espelhada de uma peça RH
function sobreposicao(a, b) {
  const ix = Math.min(a.max.x, b.max.x) - Math.max(a.min.x, b.min.x);
  const iy = Math.min(a.max.y, b.max.y) - Math.max(a.min.y, b.min.y);
  const iz = Math.min(a.max.z, -b.min.z) - Math.max(a.min.z, -b.max.z);
  if (ix <= 0 || iy <= 0 || iz <= 0) return 0;
  const vol = c => (c.max.x - c.min.x) * (c.max.y - c.min.y) * (c.max.z - c.min.z);
  const inter = ix * iy * iz;
  return inter / (vol(a) + vol(b) - inter);
}

// dobradiças: portas giram na borda da frente, para fora; a tampa sobe articulada no alto;
// o capô sobe articulado na borda de trás, junto do para-brisa
export function dobradicaUNIT(id, caixa) {
  if (id === 'TAMPA') return { pos: [caixa.max.x - 0.03, caixa.max.y - 0.03, 0], eixo: 'z', angulo: -1.25 };
  if (id === 'CAPO') return { pos: [caixa.min.x + 0.03, caixa.max.y - 0.02, 0], eixo: 'z', angulo: 1.05 };   // ~60°
  const lh = id.endsWith('LH');
  return { pos: [caixa.max.x - 0.02, (caixa.min.y + caixa.max.y) / 2, lh ? -0.90 : 0.90], eixo: 'y', angulo: lh ? -1.22 : 1.22 };   // ~70°
}

// o que abrir para trabalhar em cada peça: lista de partes móveis (as demais fecham) ou null (não mexe)
export function abrirParaUNIT(codigo) {
  if (INTERNAS.has(codigo)) return PORTAS;
  if (PORTA_MALAS.has(codigo)) return ['TAMPA'];
  if (PECAS_COFRE.has(codigo)) return ['CAPO'];
  if (/^(PT (FR|RR)|TPM|VIGIA|SPL|RETROVISOR)/.test(codigo)) return [];
  return null;
}

// pinturas por cor do veículo: troca cor e acabamento da tinta (sem cor cadastrada, fica a do arquivo).
// A tinta original tem verniz e é bem fosca por baixo, o que deixa qualquer cor escura acinzentada:
// aqui a base fica mais lisa (rugosidade baixa) para o preto e o azul ficarem profundos.
export const PINTURA = {
  GRB: { cor: 0x424249, rugosidade: 0.3, metal: 0.58, brilho: 0.45, verniz: 0.75, reflexo: 0.52 }, // cinza grafite
  WAP: { cor: 0xf4f4f1, rugosidade: 0.35, metal: 0.0, brilho: 0.5, verniz: 1.0, reflexo: 0.8 },    // branco
  BLP: { cor: 0x020203, rugosidade: 0.18, metal: 0.0, brilho: 0.25, verniz: 0.55, reflexo: 0.3 },  // preto
  BLU: { cor: 0x011838, rugosidade: 0.2, metal: 0.45, brilho: 0.4, verniz: 0.75, reflexo: 0.38 },  // azul-marinho
};

export function montarUNIT({ carro, marcar, m, cor, carregar }) {   // carregar: só para testes fora do navegador
  const tinta = PINTURA[cor] || null;                 // cor sem cadastro aqui: fica a pintura original do arquivo
  return montarGLB({
    carro, marcar,
    url: URL_MODELO, carregar,
    girarY: Math.PI,
    classificar: classificarUNIT,
    moveis: moveisUNIT,
    dobradica: dobradicaUNIT,
    ocultar: o => /热点/.test(o.name),                  // marcadores de "hotspot" do configurador
    ajustarMaterial: mt => {
      if (tinta && (mt.name.startsWith('T1_car_paint') || mt.name === 'bay_body_paint_unit')) {   // torres do cofre
        mt.color.setHex(tinta.cor); mt.map = null;
        mt.roughness = tinta.rugosidade; mt.metalness = tinta.metal;
        if ('clearcoat' in mt) { mt.clearcoat = tinta.verniz; mt.clearcoatRoughness = 0.05; }
        if ('specularIntensity' in mt) { mt.specularIntensity = tinta.brilho; mt.specularColor?.setHex(0xffffff); }
        mt.envMapIntensity = tinta.reflexo;
        mt.needsUpdate = true;
      }
    },
  }).then(r => {
    // o capô aberto mostra o lado de baixo: a pintura do arquivo só tem a face de cima
    r.pivos.find(p => p.userData.movel.id === 'CAPO')?.traverse(o => { if (o.isMesh) { o.material.side = THREE.DoubleSide; o.material.needsUpdate = true; } });
    return { ...r, abrirPara: abrirParaUNIT, internas: new Set([...INTERNAS, ...PORTA_MALAS]), cofre: PECAS_COFRE };
  });
}
