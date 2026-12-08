// Cofre do motor do UNI-T (motor 1.5 turbo transversal), desenhado por código a partir de fotos:
// o arquivo .glb não traz nada embaixo do capô. Coordenadas do sistema, em metros
// (x para a frente, y para cima, z para o lado RH). O cofre vai de x 1,17 (parede de fogo)
// a x 1,95 (radiador), entre as caixas de roda (|z| < 0,68), e tudo fica abaixo do capô fechado.
// Disposição (vista de frente, como nas fotos):
//   lado RH: reservatório de arrefecimento (rosa) e bocal do lavador (tampa azul) na frente;
//   centro/RH: motor com tampa de válvulas, 4 bobinas, coletor de admissão na frente e manta térmica atrás;
//   lado LH: bateria e caixa de fusíveis junto à parede de fogo, caixa do filtro de ar na frente,
//   mangueira sanfonada do filtro ao corpo de borboleta;
//   atrás, perto da parede de fogo: reservatório de fluido de freio (tampa amarela);
//   na frente: radiador e a cobertura frisada com o adesivo de atenção.
import * as THREE from 'three';

export const PECAS_COFRE = new Set(['MOTOR', 'BATERIA', 'CHICOTE ELÉTRICO', 'RESERVATÓRIOS']);

const MAT = {
  estrutura: { color: 0x3b3f45, metalness: 0.35, roughness: 0.6 },
  preto: { color: 0x1b1d21, roughness: 0.75 },
  fosco: { color: 0x2a2c30, roughness: 0.95 },
  aluminio: { color: 0x9da2a8, metalness: 0.75, roughness: 0.4 },
  bloco: { color: 0x5c6066, metalness: 0.6, roughness: 0.55 },
  manta: { color: 0xd3d6da, metalness: 0.9, roughness: 0.3 },
  rosa: { color: 0xe9c6d8, roughness: 0.3, transparent: true, opacity: 0.88 },
  leitoso: { color: 0xece7d8, roughness: 0.45 },
  translucido: { color: 0xd9dde0, roughness: 0.35, transparent: true, opacity: 0.85 },
  azul: { color: 0x1f63c8, roughness: 0.4 },
  amarelo: { color: 0xf2c200, roughness: 0.4 },
  laranja: { color: 0xe06a1b, roughness: 0.5 },
  vermelho: { color: 0xc62828, roughness: 0.5 },
  branco: { color: 0xf2f2f0, roughness: 0.6 },
  radiador: { color: 0x2d3034, metalness: 0.5, roughness: 0.7 },
};

// ajuste: encaixa o mesmo cofre em outro carro (desloca em x e y, estreita ou alarga em z)
export function montarCofreUNIT({ carro, marcar, ajuste = {} }) {
  const cache = new Map();
  // um material por tipo e peça (o destaque muda o material da peça inteira)
  const material = (tipo, cod) => {
    const k = tipo + '|' + cod;
    if (!cache.has(k)) cache.set(k, new THREE.MeshStandardMaterial({ ...MAT[tipo] }));
    return cache.get(k);
  };
  const grupo = new THREE.Group(); grupo.name = 'cofre do motor'; carro.add(grupo);
  grupo.position.set(ajuste.dx || 0, ajuste.dy || 0, 0); grupo.scale.z = ajuste.ez || 1;
  grupo.updateMatrixWorld(true);
  // cria a malha, posiciona e registra (cod null = estrutura, não clicável)
  function malha(geo, tipo, cod, nome, pos, rot) {
    const m = new THREE.Mesh(geo, material(tipo, cod || ''));
    m.position.set(...pos); if (rot) m.rotation.set(...rot);
    grupo.add(m); marcar(m, cod, nome);
    return m;
  }
  const caixa = (sx, sy, sz, tipo, cod, nome, pos, rot) => malha(new THREE.BoxGeometry(sx, sy, sz), tipo, cod, nome, pos, rot);
  const cilindro = (r, h, tipo, cod, nome, pos, rot, seg = 20) => malha(new THREE.CylinderGeometry(r, r, h, seg), tipo, cod, nome, pos, rot);
  const tubo = (pts, r, tipo, cod, nome) => malha(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map(p => new THREE.Vector3(...p))), 24, r, 8), tipo, cod, nome, [0, 0, 0]);
  const EZ = [Math.PI / 2, 0, 0];                 // cilindro deitado ao longo de z
  const EX = [0, 0, Math.PI / 2];                 // cilindro deitado ao longo de x

  // ---------- estrutura (não clicável) ----------
  caixa(0.03, 0.58, 1.34, 'estrutura', null, null, [1.165, 0.67, 0]);                    // parede de fogo
  if (!ajuste.semTorpedo) caixa(0.15, 0.02, 1.34, 'preto', null, null, [1.245, 0.995, 0], [0, 0, -0.12]);   // grade do torpedo
  caixa(0.76, 0.02, 1.32, 'estrutura', null, null, [1.54, 0.37, 0]);                     // fundo do cofre
  for (const s of [-1, 1]) {
    caixa(0.75, 0.46, 0.02, 'estrutura', null, null, [1.545, 0.67, s * 0.665]);           // caixas de roda internas
    caixa(0.75, 0.04, 0.06, 'estrutura', null, null, [1.545, 0.895, s * 0.645]);          // longarina superior
    cilindro(0.085, 0.20, 'estrutura', null, null, [1.33, 0.80, s * 0.565]);             // torre do amortecedor
    cilindro(0.045, 0.02, 'fosco', null, null, [1.33, 0.905, s * 0.565]);
  }
  caixa(0.04, 0.42, 1.24, 'radiador', null, null, [1.925, 0.62, 0]);                     // radiador
  caixa(0.03, 0.36, 1.10, 'preto', null, null, [1.89, 0.62, 0]);                         // defletor da ventoinha
  // cobertura frisada na frente (LH até o centro) com o adesivo de atenção
  caixa(0.15, 0.025, 0.76, 'fosco', null, null, [1.855, 0.845, -0.26]);
  for (let i = 0; i < 9; i++) caixa(0.010, 0.012, 0.70, 'fosco', null, null, [1.79 + i * 0.016, 0.862, -0.26]);
  caixa(0.06, 0.003, 0.10, 'amarelo', null, null, [1.90, 0.872, -0.10]);

  // ---------- motor ----------
  const M = 'MOTOR';
  caixa(0.26, 0.28, 0.56, 'bloco', M, 'Motor (bloco)', [1.49, 0.56, 0.12]);
  caixa(0.24, 0.10, 0.54, 'aluminio', M, 'Motor (cabeçote)', [1.49, 0.75, 0.12]);
  caixa(0.20, 0.06, 0.50, 'preto', M, 'Motor (tampa de válvulas)', [1.49, 0.83, 0.12]);
  for (let i = 0; i < 4; i++) {                                                          // bobinas
    const z = -0.045 + i * 0.11;
    caixa(0.075, 0.055, 0.07, 'preto', M, 'Motor (bobina)', [1.50, 0.885, z]);
    caixa(0.025, 0.02, 0.03, 'laranja', 'CHICOTE ELÉTRICO', 'Chicote elétrico (conector da bobina)', [1.548, 0.895, z]);
  }
  caixa(0.03, 0.035, 0.46, 'preto', M, 'Motor (régua das bobinas)', [1.45, 0.875, 0.12]);
  // coletor de admissão na frente do motor: câmara deitada e 4 dutos curvos até o cabeçote
  cilindro(0.055, 0.52, 'preto', M, 'Motor (coletor de admissão)', [1.685, 0.70, 0.12], EZ);
  for (let i = 0; i < 4; i++) {
    const z = -0.045 + i * 0.11;
    tubo([[1.69, 0.75, z], [1.67, 0.80, z], [1.62, 0.80, z], [1.60, 0.76, z]], 0.024, 'preto', M, 'Motor (coletor de admissão)');
  }
  cilindro(0.045, 0.07, 'aluminio', M, 'Motor (corpo de borboleta)', [1.675, 0.74, -0.19], EZ);
  // manta térmica (turbo e escapamento), atrás do motor, amassada como nas fotos
  const manta = new THREE.BoxGeometry(0.12, 0.18, 0.36, 6, 10, 14);
  const p = manta.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const r = Math.sin(i * 12.9898) * 43758.5453;
    const s = (r - Math.floor(r) - 0.5) * 0.012;
    p.setXYZ(i, p.getX(i) + s, p.getY(i) + s * 0.6, p.getZ(i) - s * 0.5);
  }
  manta.computeVertexNormals();
  malha(manta, 'manta', M, 'Motor (manta térmica do turbo)', [1.335, 0.73, 0.18], [0, 0, 0.03]);
  // filtro de ar (LH, na frente) e mangueira sanfonada até a borboleta
  caixa(0.28, 0.22, 0.32, 'preto', M, 'Motor (caixa do filtro de ar)', [1.72, 0.68, -0.47]);
  caixa(0.29, 0.03, 0.33, 'fosco', M, 'Motor (tampa do filtro de ar)', [1.72, 0.80, -0.47]);
  const curva = new THREE.CatmullRomCurve3([[1.64, 0.80, -0.38], [1.63, 0.84, -0.31], [1.66, 0.80, -0.25], [1.675, 0.75, -0.225]].map(q => new THREE.Vector3(...q)));
  malha(new THREE.TubeGeometry(curva, 24, 0.04, 10), 'preto', M, 'Motor (mangueira do filtro de ar)', [0, 0, 0]);
  for (let i = 1; i < 10; i++) {                                                         // gomos da sanfona
    const t = i / 10, anel = malha(new THREE.TorusGeometry(0.042, 0.008, 6, 16), 'preto', M, 'Motor (mangueira do filtro de ar)', curva.getPoint(t).toArray());
    anel.quaternion.copy(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), curva.getTangent(t)));
  }
  // vareta de óleo (alça amarela) e tampa de óleo, no lado RH do motor
  malha(new THREE.TorusGeometry(0.018, 0.006, 6, 14), 'amarelo', M, 'Motor (vareta de óleo)', [1.62, 0.875, 0.36], [0, Math.PI / 2, 0]);
  cilindro(0.004, 0.10, 'amarelo', M, 'Motor (vareta de óleo)', [1.62, 0.82, 0.36]);
  cilindro(0.028, 0.025, 'preto', M, 'Motor (tampa de óleo)', [1.44, 0.875, 0.33]);
  // alternador (frente, embaixo, RH) e mangueiras de água
  cilindro(0.06, 0.10, 'aluminio', M, 'Motor (alternador)', [1.67, 0.50, 0.33], EZ);
  tubo([[1.60, 0.62, 0.40], [1.70, 0.62, 0.45], [1.86, 0.68, 0.45]], 0.02, 'preto', M, 'Motor (mangueira do radiador)');
  tubo([[1.24, 0.86, 0.36], [1.42, 0.93, 0.50], [1.70, 0.88, 0.62], [1.87, 0.78, 0.60]], 0.009, 'aluminio', M, 'Motor (tubo do ar-condicionado)');

  // ---------- bateria (LH, junto à parede de fogo) ----------
  const B = 'BATERIA';
  caixa(0.20, 0.03, 0.28, 'fosco', B, 'Bateria (bandeja)', [1.32, 0.575, -0.33]);
  caixa(0.18, 0.19, 0.26, 'preto', B, 'Bateria', [1.32, 0.685, -0.33]);
  caixa(0.10, 0.003, 0.14, 'branco', B, 'Bateria (etiqueta)', [1.33, 0.782, -0.36]);
  cilindro(0.013, 0.025, 'vermelho', B, 'Bateria (polo positivo)', [1.38, 0.79, -0.24]);
  cilindro(0.013, 0.025, 'preto', B, 'Bateria (polo negativo)', [1.38, 0.79, -0.43]);

  // ---------- chicote elétrico e caixa de fusíveis ----------
  const C = 'CHICOTE ELÉTRICO';
  caixa(0.20, 0.16, 0.15, 'preto', C, 'Chicote elétrico (caixa de fusíveis)', [1.47, 0.77, -0.565]);
  caixa(0.21, 0.02, 0.16, 'fosco', C, 'Chicote elétrico (tampa da caixa de fusíveis)', [1.47, 0.86, -0.565]);
  tubo([[1.565, 0.875, 0.36], [1.565, 0.88, 0.12], [1.55, 0.87, -0.10], [1.50, 0.84, -0.28], [1.44, 0.84, -0.48]], 0.013, 'preto', C, 'Chicote elétrico (motor)');
  tubo([[1.52, 0.87, -0.62], [1.64, 0.88, -0.63], [1.80, 0.87, -0.62]], 0.012, 'preto', C, 'Chicote elétrico (lateral)');
  tubo([[1.38, 0.80, -0.24], [1.43, 0.82, -0.30], [1.44, 0.80, -0.48]], 0.009, 'vermelho', C, 'Chicote elétrico (cabo da bateria)');

  // ---------- reservatórios ----------
  const R = 'RESERVATÓRIOS';
  // arrefecimento: rosa translúcido, lado RH
  const tanque = malha(new THREE.CapsuleGeometry(0.075, 0.08, 6, 14), 'rosa', R, 'Reservatório de arrefecimento', [1.68, 0.76, 0.54], [0, 0, Math.PI / 2]);
  tanque.scale.set(1, 1, 0.9);
  cilindro(0.032, 0.03, 'branco', R, 'Reservatório de arrefecimento (tampa)', [1.66, 0.855, 0.54]);
  // lavador do para-brisa: bocal com tampa azul, na frente RH
  cilindro(0.022, 0.20, 'translucido', R, 'Reservatório do lavador', [1.84, 0.72, 0.50]);
  cilindro(0.038, 0.035, 'azul', R, 'Reservatório do lavador (tampa)', [1.84, 0.835, 0.50]);
  // fluido de freio: atrás, perto da parede de fogo, tampa amarela
  caixa(0.10, 0.07, 0.12, 'leitoso', R, 'Reservatório de fluido de freio', [1.24, 0.86, -0.10]);
  cilindro(0.025, 0.03, 'amarelo', R, 'Reservatório de fluido de freio (tampa)', [1.24, 0.91, -0.10]);
  // pequeno reservatório central com tampa azul (arrefecimento do turbo)
  caixa(0.10, 0.10, 0.12, 'translucido', R, 'Reservatório do arrefecimento do turbo', [1.80, 0.70, 0.27]);
  cilindro(0.03, 0.03, 'azul', R, 'Reservatório do arrefecimento do turbo (tampa)', [1.80, 0.765, 0.27]);

  return grupo;
}
