// Carros 3D a partir de arquivo .glb (modelo real do veículo).
// O arquivo é carregado, girado para o padrão do sistema (x para a frente, y para cima, z para o lado RH),
// centralizado com as rodas no chão e dividido em pedaços por peça do catálogo: cada triângulo é
// classificado pela regra do modelo (material, nome da parte e posição), então o clique e o destaque
// funcionam por peça mesmo quando o arquivo original junta várias peças numa malha só.
// Partes móveis (portas, tampa traseira) ficam presas a um pivô na dobradiça e podem abrir.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';

/**
 * Prepara a cena do .glb já carregada.
 * @param raiz        gltf.scene
 * @param classificar (ponto, info) => código da peça ou null; ponto no padrão do sistema, em metros
 * @param girarY      rotação em torno de y para a frente ficar em +x
 * @param comprimento comprimento real do carro em metros, para arquivos que não vêm em metros (o carro é escalado)
 * @param ocultar     (objeto) => true para esconder (ex.: marcadores do configurador)
 * @param moveis      ([{ malha, info }]) => Map(malha -> id da parte móvel), ex.: 'PT FR LH', 'TAMPA'
 * @param porComponente  passa ao classificar(ponto, info, comp) a parte solta do triângulo:
 *                    comp = { caixa, centro, n } (partes sem vértice em comum, ex.: banco, volante, capô)
 * @returns { base, partes: [{ malha, porPeca: Map(codigo|'' -> índices) }] }
 */
// Classificação já feita, por arquivo: [{ movel, porPeca }] na ordem das malhas. Depende só do arquivo e
// das regras do modelo (não da cor), então a segunda visita pula a parte cara (~0,5 s a 1,5 s).
const CLASSIFICADOS = new Map();

export function prepararModelo(raiz, { classificar, girarY = 0, comprimento = 0, ocultar = () => false, moveis, porComponente = false, chave = null }) {
  const base = new THREE.Group();
  base.add(raiz);
  base.rotation.y = girarY;
  raiz.traverse(o => { if (o !== raiz && ocultar(o)) o.visible = false; });
  separarGrupos(raiz);
  base.updateMatrixWorld(true);

  const visivel = o => { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; };
  const malhas = [];
  raiz.traverse(o => { if (o.isMesh && visivel(o)) malhas.push(o); });

  // centraliza: meio do carro em x/z = 0, rodas no chão (y = 0)
  const caixa = new THREE.Box3();
  malhas.forEach(m => caixa.expandByObject(m, true));
  if (comprimento) {
    const s = comprimento / (caixa.max.x - caixa.min.x);
    base.scale.setScalar(s); caixa.min.multiplyScalar(s); caixa.max.multiplyScalar(s);
  }
  const c = caixa.getCenter(new THREE.Vector3());
  base.position.set(-c.x, -caixa.min.y, -c.z);
  base.updateMatrixWorld(true);

  const guardado = chave && CLASSIFICADOS.get(chave);
  if (guardado && guardado.length === malhas.length) {
    const partes = malhas.map((m, i) => { m.userData.movel = guardado[i].movel; return { malha: m, porPeca: guardado[i].porPeca }; });
    return { base, partes };
  }

  const grupoDe = m => { let o = m; while (o.parent && o.parent !== raiz) o = o.parent; return o.name || ''; };
  const paisDe = m => { const l = []; for (let o = m.parent; o && o !== raiz; o = o.parent) l.push(o.name || ''); return l; };   // do mais próximo ao mais alto
  const lista = malhas.map(m => ({
    malha: m,
    info: { mat: m.material?.name || '', nome: m.name || m.parent?.name || '', grupo: grupoDe(m), pais: paisDe(m), caixa: caixaDaMalha(m), movel: null },
  }));
  const mapaMoveis = moveis ? moveis(lista) : new Map();
  for (const { malha, info } of lista) { info.movel = mapaMoveis.get(malha) || null; malha.userData.movel = info.movel; }

  const a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3(), centro = new THREE.Vector3();
  const partes = [];
  for (const { malha: m, info } of lista) {
    const g = m.geometry, pos = g.attributes.position;
    const idx = g.index ? g.index.array : null, n = idx ? idx.length : pos.count;
    const porPeca = new Map();
    const comp = porComponente ? componentes(m) : null;
    for (let t = 0; t < n; t += 3) {
      const i0 = idx ? idx[t] : t, i1 = idx ? idx[t + 1] : t + 1, i2 = idx ? idx[t + 2] : t + 2;
      a.fromBufferAttribute(pos, i0).applyMatrix4(m.matrixWorld);
      b.fromBufferAttribute(pos, i1).applyMatrix4(m.matrixWorld);
      d.fromBufferAttribute(pos, i2).applyMatrix4(m.matrixWorld);
      centro.copy(a).add(b).add(d).divideScalar(3);
      const cod = classificar(centro, info, comp ? comp.lista[comp.porTri[t / 3]] : null) || '';
      let l = porPeca.get(cod); if (!l) porPeca.set(cod, l = []);
      l.push(i0, i1, i2);
    }
    partes.push({ malha: m, porPeca });
  }
  if (chave) CLASSIFICADOS.set(chave, partes.map(p => ({ movel: p.malha.userData.movel, porPeca: p.porPeca })));
  return { base, partes };
}

/**
 * Troca cada malha pelos pedaços de cada peça e registra os pedaços clicáveis.
 * @param marcar   (malha, codigo|null) => registra a malha (peça clicável ou parte fixa)
 * @param material (materialOriginal, codigo) => material do pedaço (um por peça, para o destaque)
 */
export function dividirPorPeca(partes, { marcar, material, movelPeca }) {
  for (const { malha, porPeca } of partes) {
    if (porPeca.size === 1) {
      const [cod] = porPeca.keys();
      malha.material = material(malha.material, cod);
      if (movelPeca) malha.userData.movel = movelPeca(cod, malha.userData.movel) || null;
      marcar(malha, cod || null);
      continue;
    }
    const g = malha.geometry, pai = malha.parent;
    for (const [cod, indices] of porPeca) {
      const ng = new THREE.BufferGeometry();
      for (const [nome, attr] of Object.entries(g.attributes)) ng.setAttribute(nome, attr);   // atributos compartilhados
      ng.setIndex(indices);
      const pedaco = new THREE.Mesh(ng, material(malha.material, cod));
      pedaco.name = `${malha.name}#${cod || 'fixo'}`;
      pedaco.userData.movel = movelPeca ? movelPeca(cod, malha.userData.movel) || null : malha.userData.movel;
      pedaco.position.copy(malha.position); pedaco.quaternion.copy(malha.quaternion); pedaco.scale.copy(malha.scale);
      pai.add(pedaco);
      marcar(pedaco, cod || null);
    }
    pai.remove(malha);
  }
}

/**
 * Prende cada parte móvel a um pivô na dobradiça.
 * @param dobradica (id, caixaFechada) => { pos: [x, y, z], eixo: 'y' | 'z', angulo: radianos para abrir }
 * @returns lista de pivôs; pivo.userData.movel = { id, eixo, angulo, caixa, abertura, alvo }
 */
export function montarMoveis(carro, base, dobradica) {
  const porId = new Map();
  base.traverse(o => { if (o.isMesh && o.userData.movel) { const l = porId.get(o.userData.movel) || []; l.push(o); porId.set(o.userData.movel, l); } });
  const pivos = [];
  carro.updateMatrixWorld(true);
  for (const [id, malhas] of porId) {
    const caixa = new THREE.Box3(); malhas.forEach(m => caixa.union(caixaDaMalha(m)));
    const dob = dobradica(id, caixa); if (!dob) continue;
    const pivo = new THREE.Group(); pivo.name = 'pivo ' + id;
    pivo.position.set(...dob.pos);
    carro.add(pivo); pivo.updateMatrixWorld(true);
    malhas.forEach(m => pivo.attach(m));     // mantém a posição no mundo
    pivo.userData.movel = { id, eixo: dob.eixo, angulo: dob.angulo, caixa, abertura: 0, alvo: 0 };
    pivos.push(pivo);
  }
  return pivos;
}

// caixa só dos vértices usados pela malha (os pedaços compartilham os vértices da malha original)
function caixaDaMalha(m) {
  const pos = m.geometry.attributes.position, idx = m.geometry.index, v = new THREE.Vector3(), c = new THREE.Box3();
  m.updateWorldMatrix(true, false);
  const n = idx ? idx.count : pos.count;
  for (let i = 0; i < n; i++) c.expandByPoint(v.fromBufferAttribute(pos, idx ? idx.getX(i) : i).applyMatrix4(m.matrixWorld));
  return c;
}

// partes soltas de uma malha (triângulos ligados por vértices na mesma posição), em coordenadas do mundo
export function componentes(m) {
  const pos = m.geometry.attributes.position, idx = m.geometry.index;
  const n = idx ? idx.count : pos.count, vi = i => idx ? idx.getX(i) : i;
  const chave = new Map(), id = new Int32Array(pos.count);
  for (let i = 0; i < pos.count; i++) {
    const k = Math.round(pos.getX(i) * 1e4) + ',' + Math.round(pos.getY(i) * 1e4) + ',' + Math.round(pos.getZ(i) * 1e4);
    let v = chave.get(k); if (v === undefined) chave.set(k, v = chave.size); id[i] = v;
  }
  const pai = new Int32Array(chave.size); for (let i = 0; i < pai.length; i++) pai[i] = i;
  const raiz = i => { while (pai[i] !== i) { pai[i] = pai[pai[i]]; i = pai[i]; } return i; };
  for (let t = 0; t < n; t += 3) { const a = raiz(id[vi(t)]); pai[raiz(id[vi(t + 1)])] = a; pai[raiz(id[vi(t + 2)])] = a; }
  const porRaiz = new Map(), lista = [], porTri = new Int32Array(n / 3), v = new THREE.Vector3();
  for (let t = 0; t < n; t += 3) {
    const r = raiz(id[vi(t)]); let c = porRaiz.get(r);
    if (c === undefined) { porRaiz.set(r, c = lista.length); lista.push({ caixa: new THREE.Box3(), n: 0 }); }
    porTri[t / 3] = c; lista[c].n++;
    for (let k = 0; k < 3; k++) lista[c].caixa.expandByPoint(v.fromBufferAttribute(pos, vi(t + k)).applyMatrix4(m.matrixWorld));
  }
  for (const c of lista) c.centro = c.caixa.getCenter(new THREE.Vector3());
  return { lista, porTri };
}

// malhas com vários materiais (comum em .fbx) viram uma malha por material
function separarGrupos(raiz) {
  const multi = []; raiz.traverse(o => { if (o.isMesh && Array.isArray(o.material)) multi.push(o); });
  for (const m of multi) {
    const g = m.geometry, pai = m.parent;
    const idx = g.index ? g.index.array : null;
    const porMat = new Map();
    for (const gr of g.groups) {
      const l = porMat.get(gr.materialIndex) || []; porMat.set(gr.materialIndex, l);
      for (let i = gr.start; i < gr.start + gr.count; i++) l.push(idx ? idx[i] : i);
    }
    for (const [mi, indices] of porMat) {
      const ng = new THREE.BufferGeometry();
      for (const [nome, attr] of Object.entries(g.attributes)) ng.setAttribute(nome, attr);
      ng.setIndex(indices);
      const p = new THREE.Mesh(ng, m.material[mi]); p.name = m.name + '~' + (m.material[mi]?.name || mi);
      p.position.copy(m.position); p.quaternion.copy(m.quaternion); p.scale.copy(m.scale);
      pai.add(p);
    }
    pai.remove(m);
  }
}

// Arquivo já interpretado, guardado enquanto a página estiver aberta: interpretar custa de 0,3 s (.glb)
// a 0,9 s (.fbx). Cada uso recebe uma cópia da cena (geometrias, materiais e texturas compartilhados);
// a preparação abaixo só mexe na cópia e cria materiais novos, então o original fica intacto.
const MODELOS = new Map();
// os .glb do sistema vêm comprimidos (Draco) e com texturas em WebP; o decodificador fica em vendor/
let _draco = null;
function leitor() {
  if (!_draco) { _draco = new DRACOLoader().setDecoderPath('/static/audit3d/three/addons/libs/draco/'); }
  return new GLTFLoader().setDRACOLoader(_draco);
}
export function carregarGuardado(url, carregar) {
  if (!MODELOS.has(url)) {
    const p = carregar ? carregar() : leitor().loadAsync(url);
    MODELOS.set(url, p.catch(e => { MODELOS.delete(url); throw e; }));
  }
  return MODELOS.get(url).then(g => ({ ...g, scene: g.scene.clone(true) }));
}

/** Carrega o .glb, prepara e registra. Devolve as medidas para a câmera e as partes móveis. */
export async function montarGLB({ carro, marcar, url, classificar, girarY, comprimento, ocultar, ajustarMaterial, converterMaterial, carregar, moveis, movelPeca, dobradica, porComponente }) {
  const gltf = await carregarGuardado(url, carregar);
  const { base, partes } = prepararModelo(gltf.scene, { classificar, girarY, comprimento, ocultar, moveis, porComponente, chave: url });
  const cache = new Map();
  dividirPorPeca(partes, {
    marcar, movelPeca,
    material: (orig, cod) => {
      const k = orig.uuid + '|' + cod;
      if (!cache.has(k)) { const mt = converterMaterial ? converterMaterial(orig) : orig.clone(); ajustarMaterial?.(mt); cache.set(k, mt); }
      return cache.get(k);
    },
  });
  carro.add(base);
  base.updateMatrixWorld(true);
  const caixa = new THREE.Box3().setFromObject(base, true);
  const pivos = dobradica ? montarMoveis(carro, base, dobradica) : [];
  return { centroY: caixa.getCenter(new THREE.Vector3()).y, caixa, pivos };
}
