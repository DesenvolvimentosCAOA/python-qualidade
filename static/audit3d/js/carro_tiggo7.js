// TIGGO 7 (modelo T1E) a partir de modelos3d/tiggo7.glb (vem de glp/Tiggo 7, ajustado no Blender e
// reduzido com ferramentas/otimizar_glb.py). No arquivo a frente aponta para +z e o lado LH para +x:
// girando 90° fica no padrão do sistema (x para a frente, y para cima, z para o lado RH).
// Referências: carro de -2,28 a +2,28; portas dianteiras de x -0,22 a 0,87, traseiras de -1,27 a -0,15;
// tampa traseira atrás de x -1,6, entre as lanternas laterais (|z| < 0,67).
// O arquivo é uma malha só, separada por material (pintura, cromado, interior...): cada peça sai das
// partes soltas (comp) de cada material, pela caixa delas. Quando uma parte solta atravessa duas peças
// (friso das janelas, que passa pelas duas portas), o corte é feito triângulo a triângulo.
// Partes móveis: o código devolvido pode vir como 'PEÇA|MÓVEL' (ex.: 'FORRO DE PORTA|PT FR LH'),
// para a mesma peça do catálogo ficar em partes móveis diferentes; o registro recebe só a peça.
import * as THREE from 'three';
import { montarGLB } from './carro_glb.js';
import { montarCofreUNIT, PECAS_COFRE } from './cofre_unit.js';
import { PINTURA } from './carro_unit.js';

const URL_MODELO = '/static/audit3d/modelos3d/tiggo7.glb';
export const PORTAS = ['PT FR LH', 'PT RR LH', 'PT FR RH', 'PT RR RH'];
export const INTERNAS = new Set(['PAINEL DE INSTRUMENTOS', 'CONSOLE CENTRAL', 'VOLANTE', 'BANCO DIANTEIRO', 'BANCO TRASEIRO', 'FORRO DE TETO', 'FORRO DE PORTA', 'CARPETE']);
export const PORTA_MALAS = new Set(['CARPETE PORTA-MALAS', 'FORRO LATERAL PORTA-MALAS']);

const RODAS = new Set(['Pneu', 'Roda_diamantada', 'Roda_grafite', 'Pinca_freio']);
const LANTERNAS = new Set(['Lente_lanterna_vermelha', 'LED_lanterna']);
const CORTE_PORTAS = -0.19;           // entre a porta dianteira e a traseira
const tamanho = b => Math.max(b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z);
const cruzaMeio = b => b.min.z < 0 && b.max.z > 0;
// distância do centro do carro até o lado de dentro da parte (0 quando ela atravessa o meio)
const dentro = b => cruzaMeio(b) ? 0 : Math.min(Math.abs(b.min.z), Math.abs(b.max.z));
const fora = b => Math.max(Math.abs(b.min.z), Math.abs(b.max.z));
const ladoDe = (b, p) => ((cruzaMeio(b) ? p.z : (b.min.z + b.max.z) / 2) > 0 ? 'RH' : 'LH');

// porta onde a parte está inteira, ou null; o friso que passa pelas duas portas é cortado por triângulo
function portaDe(b, p, mat) {
  if (b.min.x < -1.285 || b.max.x > 0.92 || b.min.y < 0.2 || b.max.y > 1.6 || dentro(b) < 0.555) return null;
  if (b.max.y < 0.33) return null;                       // presilhas embaixo da soleira: com a porta aberta ficariam soltas
  // coluna B (entre as portas, do lado de dentro): acabamento, guia e fita do cinto ficam no carro
  if (mat !== 'Pintura_branco' && b.max.x - b.min.x < 0.2 && b.min.x > -0.4 && b.max.x < -0.05 &&
      fora(b) < 0.83 && b.max.y - b.min.y > 0.12) return null;
  const cruza = b.min.x < -0.31 && b.max.x > -0.07;
  if (cruza && mat !== 'Cromado') return null;           // acabamento de coluna, entre as portas
  const x = cruza ? p.x : (b.min.x + b.max.x) / 2;
  return `PT ${x > CORTE_PORTAS ? 'FR' : 'RR'} ${ladoDe(b, p)}`;
}

// tampa traseira: tudo o que fica inteiro atrás de x -1,6, entre as lanternas laterais e acima do para-choque
// (as pecinhas da dobradiça, na frente de x -1,66, e as tirinhas da coluna traseira, fora do vidro, ficam no carro)
const naTampa = b => b.max.x < -1.6 && fora(b) < 0.74 && b.min.y > 0.56 &&
  !(tamanho(b) < 0.12 && b.max.x > -1.66) && !(tamanho(b) < 0.3 && b.min.x > -1.9 && dentro(b) > 0.6) &&
  !(b.min.x > -2.05 && b.max.x > -1.72 && fora(b) > 0.66);   // frisos da coluna traseira, ao lado do vidro
// a soleira do porta-malas (frisos e acabamentos abaixo da borda do painel da placa, y < 0,66) fica na
// carroceria; o painel com a placa, o letreiro e o friso sobe com a tampa
const tampa = b => (b.min.y < 0.66 && b.max.y < 0.76 ? 'TPM' : 'TPM|TAMPA');
const LARGURA_TAMPA = 0.72;           // a tampa vai até |z| 0,72; as lanternas laterais ficam depois disso

// peças internas: pela parte inteira quando ela é pequena (banco, volante), senão pelo triângulo
function interna(p, b) {
  const grande = tamanho(b) > 1.0;
  const c = grande ? p : b.getCenter(new THREE.Vector3());
  const { x, y } = c, az = Math.abs(c.z);
  if (x < -1.4) return y < 0.85 && az < 0.75 ? 'CARPETE PORTA-MALAS' : y < 1.2 && az < 0.75 ? 'FORRO LATERAL PORTA-MALAS' : null;
  if (x > 0.28 && x < 0.6 && y > 1.3 && az < 0.2) return null;                       // retrovisor interno
  if (y > 1.45) return 'FORRO DE TETO';
  if (!grande && x > 0.25 && x < 0.47 && c.z > -0.55 && c.z < -0.15 && y > 0.85 && y < 1.1) return 'VOLANTE';
  if (y < 0.45 && x < 0.9) return 'CARPETE';
  if (x > 0.45) return x < 0.95 && y < 1.25 && az < 0.66 ? 'PAINEL DE INSTRUMENTOS' : null;   // na frente disso é o vão do motor
  if (az > 0.62) return null;                                                        // laterais e colunas
  if (az < 0.2 && x > -0.6 && y < 1.0) return 'CONSOLE CENTRAL';
  return x > -0.45 ? 'BANCO DIANTEIRO' : 'BANCO TRASEIRO';
}

export function classificarT1E(p, { mat }, comp) {
  const b = comp.caixa, c = comp.centro, lado = ladoDe(b, p);

  // rodas: só o que está em volta do cubo (o ajuste do arquivo deixou forros de porta com o material do pneu)
  if (RODAS.has(mat) && Math.abs(c.x) > 0.95 && Math.abs(c.x) < 1.75 && b.max.y < 0.8) return `RODA ${c.x > 0 ? 'FR' : 'RR'} ${lado}`;

  // carroceria pintada: cada parte solta é uma peça
  if (mat === 'Pintura_branco') {
    const porta = portaDe(b, p, mat);
    if (porta) return `${porta}|${porta}`;
    if (b.min.y > 1.4) return c.x < -1.76 ? 'SPL|TAMPA' : 'TETO';                 // aerofólio; teto e calhas
    if (b.max.x < -1.9 && fora(b) < LARGURA_TAMPA) return tampa(b);
    if (b.min.x > 1.0 && b.min.y > 0.9) return 'CAPO|CAPO';
    if (b.min.x > 1.5) return 'PCH FR';
    if (b.max.x < -1.5) return 'PCH RR';
    if (b.min.x > 0.7) return `PRL ${lado}`;
    if (tamanho(b) < 0.25 && c.x < -1.3 && Math.abs(c.z) > 0.8) return 'PORTINHOLA';
    if (tamanho(b) > 1.5) {                                                        // laterais inteiras
      if (p.y > 1.5) return 'TETO';
      if (p.x < -1.27) return `LAT ${lado}`;
      if (p.y < 0.36 && p.x < 0.9) return `SLR ${lado}`;
    }
    return null;                                                                   // colunas, batentes
  }

  // retrovisores externos (capa, espelho, base): presos à porta dianteira
  if (mat === 'Capa_retrovisor' || (mat === 'Espelho' && Math.abs(c.z) > 0.5) ||
      (tamanho(b) < 0.4 && c.x > 0.45 && c.x < 0.85 && c.y > 1.08 && c.y < 1.35 && Math.abs(c.z) > 0.79)) {
    return `RETROVISOR ${lado}|PT FR ${lado}`;
  }

  if (mat === 'Vidro_fume') {
    if (b.min.x > 0.2) return 'PARA-BRISA';
    if (c.x < -1.95 && cruzaMeio(b)) return 'VIGIA|TAMPA';
    const porta = portaDe(b, p, mat);
    return porta ? `${porta}|${porta}` : `LAT ${lado}`;                            // vidro fixo atrás da porta
  }

  if (mat === 'Lente_farol') return c.y > 0.8 && Math.abs(c.z) > 0.3 ? `FAROL ${lado}` : 'PCH FR';
  if (mat === 'Cromado_escuro_grade' || mat === 'Placa_frontal') return 'PCH FR';
  if (mat === 'Placa_traseira') return naTampa(b) ? tampa(b) : 'PCH RR';

  // lanternas: a faixa do meio fica na tampa; abaixo da faixa são refletores e luz de placa
  if (LANTERNAS.has(mat)) {
    if (c.y > 1.0) return fora(b) < LARGURA_TAMPA ? `LANTERNA ${lado}|TAMPA` : `LANTERNA ${lado}`;
    return naTampa(b) ? tampa(b) : 'PCH RR';
  }

  // demais materiais (cromado, preto brilhante, plástico fosco, interior)
  const grande = tamanho(b) > 1.0, q = grande ? p : c;

  // frente: grade, para-choque e as carcaças dos faróis
  if (q.x > 1.6) return q.y > 0.84 && Math.abs(q.z) > 0.37 ? `FAROL ${lado}` : 'PCH FR';

  // traseira: carcaças das lanternas, tampa, aerofólio, para-choque
  if (b.min.x < -1.7 && b.min.y > 0.98 && b.max.y < 1.21) return fora(b) < LARGURA_TAMPA ? `LANTERNA ${lado}|TAMPA` : `LANTERNA ${lado}`;
  if (naTampa(b)) return b.min.y > 1.45 ? 'SPL|TAMPA' : tampa(b);
  if (q.x < -1.6 && q.y < 1.0 && Math.abs(q.z) < 0.95 && (mat !== 'Interior_preto' || q.y < 0.65)) return 'PCH RR';

  if (mat === 'Plastico_preto_fosco') {
    if (b.min.y > 1.55) return 'TETO';                                             // barras do teto
    if (b.max.y < 0.32) return `SLR ${lado}`;                                     // soleiras
    if (b.min.x > 0.7) return `PRL ${lado}`;                                      // caixas de roda
    if (b.max.x < -1.2) return `LAT ${lado}`;
  }

  // portas: o lado de dentro, até a linha da cintura, é o forro
  const porta = portaDe(b, p, mat);
  if (porta) {
    const interno = mat === 'Interior_preto' || mat === 'Preto_brilhante' || RODAS.has(mat);
    return interno && Math.abs(p.z) < 0.8 && p.y < 1.15 ? `FORRO DE PORTA|${porta}` : `${porta}|${porta}`;
  }

  // frisos e barras do teto, molduras dos vidros fixos
  if (mat === 'Cromado' || mat === 'Plastico_preto_fosco') {
    if (b.min.y > 1.4) return 'TETO';
    if (Math.abs(q.z) > 0.6) return q.x < -1.1 && q.y > 1.1 ? `LAT ${lado}` : null;
  }
  if (mat === 'Preto_brilhante' && b.min.y > 1.1 && dentro(b) > 0.4 && b.min.x < -1.1 && b.max.x < -0.9) return `LAT ${lado}`;

  return interna(p, b);
}

const movelPecaT1E = cod => (cod.split('|')[1] || null);

export function dobradicaT1E(id, caixa) {
  if (id === 'TAMPA') return { pos: [caixa.max.x - 0.03, caixa.max.y - 0.03, 0], eixo: 'z', angulo: -1.25 };
  if (id === 'CAPO') return { pos: [caixa.min.x + 0.03, caixa.max.y - 0.02, 0], eixo: 'z', angulo: 1.05 };
  const lh = id.endsWith('LH');
  return { pos: [caixa.max.x - 0.02, (caixa.min.y + caixa.max.y) / 2, lh ? -0.9 : 0.9], eixo: 'y', angulo: lh ? -1.22 : 1.22 };
}

export function abrirParaT1E(codigo) {
  if (INTERNAS.has(codigo)) return PORTAS;
  if (PORTA_MALAS.has(codigo)) return ['TAMPA'];
  if (PECAS_COFRE.has(codigo)) return ['CAPO'];
  if (/^(PT (FR|RR)|TPM|VIGIA|SPL|RETROVISOR)/.test(codigo)) return [];
  return null;
}

// a pintura (carroceria e capas dos retrovisores) segue a cor do veículo; o resto fica como no arquivo
export function materialT1E(orig, cor) {
  const t = PINTURA[cor];
  if (!t || (orig.name !== 'Pintura_branco' && orig.name !== 'Capa_retrovisor')) return orig.clone();
  const m = new THREE.MeshPhysicalMaterial({
    color: t.cor, roughness: t.rugosidade, metalness: t.metal, clearcoat: t.verniz, clearcoatRoughness: 0.05,
    specularIntensity: t.brilho, envMapIntensity: t.reflexo, side: THREE.DoubleSide,
  });
  m.name = orig.name;
  return m;
}

export function montarT1E({ carro, marcar, cor, carregar }) {   // carregar: só para testes fora do navegador
  return montarGLB({
    carro,
    marcar: (malha, cod) => marcar(malha, cod ? cod.split('|')[0] : cod),
    url: URL_MODELO, carregar,
    girarY: Math.PI / 2,
    porComponente: true,
    classificar: classificarT1E,
    movelPeca: movelPecaT1E,
    dobradica: dobradicaT1E,
    converterMaterial: orig => materialT1E(orig, cor),
  }).then(r => {
    // o arquivo não tem nada embaixo do capô: o mesmo cofre do UNI-T, encaixado neste vão
    montarCofreUNIT({ carro, marcar, ajuste: { dx: 0, dy: 0.05, ez: 0.92, semTorpedo: true } });
    return { ...r, abrirPara: abrirParaT1E, internas: new Set([...INTERNAS, ...PORTA_MALAS]), cofre: PECAS_COFRE };
  });
}
