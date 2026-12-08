'use strict';
/* Defeitos falados: grava o microfone em WAV (16 kHz, mono, 16 bits), manda para o servidor transcrever
   (Whisper, neste computador) e separa o texto em defeitos, achando a peça e o tipo no catálogo.
   Funções puras (normalizar, interpretar) não dependem da tela e são testadas no node. */
/* Auditoria: defeitos falados. Mesma lógica do AUDIT_FINAL; só o envio do áudio usa o endereço do QAPP e o erro vem como {ok:false, error}. */
const VOZ = (function () {
  const MAX_SEGUNDOS = 55;
  const TAXA = 16000;

  /* ---------- gravação ---------- */
  function resumir(blocos, taxaOrigem) {
    let total = 0;
    for (const b of blocos) total += b.length;
    const entrada = new Float32Array(total);
    let pos = 0;
    for (const b of blocos) { entrada.set(b, pos); pos += b.length; }
    const razao = taxaOrigem / TAXA, n = Math.floor(total / razao), saida = new Float32Array(n);
    for (let i = 0; i < n; i++) {                       // média da janela: serve de filtro contra chiado agudo
      const a = Math.floor(i * razao), b = Math.max(a + 1, Math.min(total, Math.floor((i + 1) * razao)));
      let s = 0;
      for (let j = a; j < b; j++) s += entrada[j];
      saida[i] = s / (b - a);
    }
    let pico = 0;
    for (let i = 0; i < n; i++) pico = Math.max(pico, Math.abs(saida[i]));
    const ganho = pico > 0.001 ? Math.min(8, 0.9 / pico) : 1;   // microfone baixo: sobe o volume, sem estourar
    for (let i = 0; i < n; i++) saida[i] *= ganho;
    return saida;
  }

  function wav(amostras) {
    const buf = new ArrayBuffer(44 + amostras.length * 2), v = new DataView(buf);
    const txt = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    txt(0, 'RIFF'); v.setUint32(4, 36 + amostras.length * 2, true); txt(8, 'WAVE'); txt(12, 'fmt ');
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, TAXA, true); v.setUint32(28, TAXA * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    txt(36, 'data'); v.setUint32(40, amostras.length * 2, true);
    for (let i = 0; i < amostras.length; i++) v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, amostras[i])) * 32767, true);
    return new Blob([buf], { type: 'audio/wav' });
  }

  /* Começa a gravar. Devolve { parar(): Promise<Blob>, cancelar() }. aoNivel(0..1) e aoTempo(segundos) são opcionais. */
  async function gravar({ aoNivel, aoTempo, aoLimite } = {}) {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw { message: window.isSecureContext ? 'Este navegador não permite usar o microfone.' : 'O microfone só funciona pelo endereço https.' };
    }
    let fluxo;
    try {
      fluxo = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      throw { message: e?.name === 'NotAllowedError' ? 'Permita o uso do microfone para falar o defeito.' : 'Não foi possível abrir o microfone.' };
    }
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === 'suspended') ctx.resume();                 // Safari/iOS cria suspenso e gravaria vazio
    const fonte = ctx.createMediaStreamSource(fluxo), proc = ctx.createScriptProcessor(4096, 1, 1);
    const mudo = ctx.createGain(); mudo.gain.value = 0;           // o processador só roda se estiver ligado à saída
    const blocos = []; let amostras = 0, fim = false;
    proc.onaudioprocess = ev => {
      if (fim) return;
      const b = new Float32Array(ev.inputBuffer.getChannelData(0));
      blocos.push(b); amostras += b.length;
      if (aoNivel) { let s = 0; for (let i = 0; i < b.length; i++) s += b[i] * b[i]; aoNivel(Math.min(1, Math.sqrt(s / b.length) * 6)); }
      const seg = amostras / ctx.sampleRate;
      if (aoTempo) aoTempo(seg);
      if (seg >= MAX_SEGUNDOS && aoLimite) aoLimite();
    };
    fonte.connect(proc); proc.connect(mudo); mudo.connect(ctx.destination);
    const encerrar = () => { fim = true; try { proc.disconnect(); fonte.disconnect(); } catch (e) { /* já solto */ } fluxo.getTracks().forEach(t => t.stop()); const taxa = ctx.sampleRate; ctx.close(); return taxa; };
    return {
      parar: async () => { const taxa = encerrar(); return wav(resumir(blocos, taxa)); },
      cancelar: () => { encerrar(); },
    };
  }

  /* envia o áudio e devolve o texto falado */
  async function transcrever(blob, idioma, url) {
    let r;
    try {
      r = await fetch(`${url}?idioma=${encodeURIComponent(idioma || 'pt')}`, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'audio/wav', 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' }, body: blob });
    } catch (e) { throw { message: 'Sem conexão com o servidor.' }; }
    let j; try { j = await r.json(); } catch (e) { throw { message: `Erro do servidor (${r.status})` }; }
    if (!r.ok || j.ok === false) throw { message: j.error || `Erro ${r.status}` };
    return j.texto;
  }

  /* ---------- texto -> defeitos ---------- */
  const normalizar = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/para[ -]?(choque|lama|brisa)s?/g, 'para $1').replace(/porta[ -]?malas/g, 'porta malas')
    .replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
  const PARADAS = new Set(['de', 'do', 'da', 'dos', 'das', 'e', 'o', 'a']);
  const palavras = s => normalizar(s).split(' ').filter(Boolean);

  // lado e posição falados viram as siglas do catálogo
  const SIGLAS = [[/^esquerd/, 'lh'], [/^direit/, 'rh'], [/^lh$/, 'lh'], [/^rh$/, 'rh']];
  function simples(p) {
    for (const [re, sigla] of SIGLAS) if (re.test(p)) return sigla;
    return p.endsWith('s') && p.length > 3 ? p.slice(0, -1) : p;
  }
  function igual(a, b) {
    return a === b || (a.length >= 6 && b.length >= 6 && a.slice(0, -1) === b.slice(0, -1));
  }
  const conjunto = txt => palavras(txt).map(simples);

  // jeitos comuns de falar a peça ou o tipo que não estão no nome do catálogo
  const APELIDO_PECA = {
    'chicote eletrico': ['chicote', 'fiacao'], 'reservatorios': ['reservatorio', 'vaso de expansao'],
    'portinhola': ['tampa de combustivel', 'tampa do tanque'], 'painel de instrumentos': ['painel', 'quadro de instrumentos'],
    'console central': ['console'], 'spl': ['aerofolio'], 'tpm': ['tampa traseira', 'tampa da mala'],
    'vigia': ['vigia', 'vidro traseiro'], 'para brisa': ['parabrisa', 'vidro dianteiro'],
    'forro de teto': ['teto interno'], 'banco dianteiro': ['banco da frente'], 'banco traseiro': ['banco de tras'],
    'estepe': ['estepe', 'macaco', 'ferramentas'], 'lat lh': ['lateral esquerda'], 'lat rh': ['lateral direita'],
  };
  const APELIDO_TIPO = {
    risco: ['arranhao', 'arranhado', 'riscado', 'riscou'], amassado: ['amassou', 'amassadura', 'batida', 'afundado'],
    'defeito de pintura': ['pintura', 'tinta', 'escorrimento', 'casca de laranja'], mancha: ['manchado', 'manchada'],
    ruido: ['barulho', 'rangido', 'chiado', 'estalo', 'zumbido'], 'nao funciona': ['nao funcionando', 'nao liga', 'parado'],
    'mau funcionamento': ['funcionando mal', 'falhando'], 'infiltracao de agua': ['infiltracao', 'agua', 'umidade', 'molhado'],
    vazamento: ['vazando', 'vaza', 'vazou'], 'fixacao solta': ['solto', 'solta', 'soltando', 'frouxo', 'frouxa'],
    'peca faltante': ['faltando', 'falta', 'faltante', 'sem a peca'],
    'peca danificada': ['danificado', 'danificada', 'quebrado', 'quebrada', 'trincado', 'trincada', 'rachado', 'rachada'],
    'folga desalinhamento': ['desalinhado', 'desalinhada', 'desnivelado', 'desnivelada', 'folga irregular'],
    'sujeira contaminacao': ['sujo', 'suja', 'contaminado', 'contaminada', 'poeira'],
    'encaixe incompleto': ['mal encaixado', 'mal encaixada', 'nao encaixa'], 'falha eletrica': ['curto', 'queimado'],
    avaria: ['avariado', 'avariada'],
  };

  // grupos de palavras: o item combina se um dos grupos aparece inteiro na frase
  function grupos(nome, apelidos) {
    const base = nome.replace(/\(([^)]*)\)/g, ' | $1 | ');
    const g = base.split(/\s\/\s|\|| e /).map(conjunto).map(l => l.filter(w => !PARADAS.has(w)));
    const comTudo = conjunto(nome.replace(/[()/]/g, ' ')).filter(w => !PARADAS.has(w));
    const lista = g.length > 1 ? g.concat([comTudo]) : [comTudo];
    for (const a of apelidos || []) lista.push(conjunto(a).filter(w => !PARADAS.has(w)));
    return lista.filter(l => l.length);
  }
  function casa(palavrasFrase, grupo) {
    return grupo.every(w => palavrasFrase.some(p => igual(p, w)));
  }
  function melhor(frase, itens, apelidos, chave) {
    const ps = conjunto(frase);
    let top = 0, achados = [];
    for (const it of itens) {
      const nome = chave(it), gs = grupos(nome, apelidos[normalizar(nome)] || apelidos[normalizar(it.codigo)]);
      const pontos = Math.max(0, ...gs.filter(g => casa(ps, g)).map(g => g.length));
      if (!pontos) continue;
      if (pontos > top) { top = pontos; achados = [it]; } else if (pontos === top) achados.push(it);
    }
    return achados;
  }

  /* peça: devolve { codigo, nomeou }; só dá o código quando uma única peça combina melhor que as outras */
  function acharPeca(frase, pecas) {
    const a = melhor(frase, pecas.filter(p => p.ativo !== false), APELIDO_PECA, p => p.nome);
    return { codigo: a.length === 1 ? a[0].codigo : null, nomeou: a.length > 0 };
  }
  /* tipo de defeito: o que aparece primeiro na frase, entre os que combinam */
  function acharTipo(frase, tipos) {
    const a = melhor(frase, tipos.filter(t => t.ativo !== false), APELIDO_TIPO, t => t.nome);
    if (a.length <= 1) return a[0] || null;
    const norm = normalizar(frase);
    const pos = t => Math.min(...grupos(t.nome, APELIDO_TIPO[normalizar(t.nome)]).map(g => Math.min(...g.map(w => { const i = norm.indexOf(w.slice(0, 5)); return i < 0 ? 1e9 : i; }))));
    return a.slice().sort((x, y) => pos(x) - pos(y))[0];
  }

  const CORTES = /\b(?:próximo defeito|proximo defeito|outro defeito|novo defeito|mais um defeito|próxima peça|proxima peca|outra peça|outra peca)\b/i;
  function separar(texto) {
    const frases = String(texto ?? '').replace(/[ \t]+/g, ' ').split(/(?<=[.!?;])\s+|\n+/);
    const saida = [];
    for (const f of frases) {
      for (const p of f.split(CORTES)) { const t = p.replace(/^[\s,.:;-]+|[\s,.:;-]+$/g, ''); if (t) saida.push(t); }
    }
    return saida;
  }

  /* "risco na porta e amassado no capô": divide quando o segundo trecho cita outra peça */
  function dividirPorPeca(frase, pecas) {
    const partes = frase.split(/\s+e\s+|,\s*|\s+depois\s+|\s+também\s+|\s+tambem\s+/i);
    if (partes.length < 2) return [frase];
    const saida = [];
    let atual = '', temPeca = false;
    for (const p of partes) {
      const cita = acharPeca(p, pecas).nomeou;
      if (atual && temPeca && cita) { saida.push(atual); atual = p; temPeca = true; continue; }
      atual = atual ? atual + ', ' + p : p; temPeca = temPeca || cita;
    }
    if (atual) saida.push(atual);
    return saida;
  }

  const maiuscula = s => s.charAt(0).toLocaleUpperCase('pt-BR') + s.slice(1);

  /* texto falado -> [{ texto, peca_codigo, classe, tipo_id }] (o que não foi reconhecido fica em branco) */
  function interpretar(texto, cad) {
    const defeitos = [];
    for (const frase of separar(texto)) {
      for (const parte of dividirPorPeca(frase, cad.peca)) {
        const limpo = parte.replace(/^[\s,.:;-]+|[\s,.:;-]+$/g, '');
        if (conjunto(limpo).length < 1) continue;
        const peca = acharPeca(limpo, cad.peca), tipo = acharTipo(limpo, cad.tipo);
        defeitos.push({ texto: maiuscula(limpo), peca_codigo: peca.codigo, classe: tipo ? tipo.classe : null, tipo_id: tipo ? tipo.id : null });
      }
    }
    return defeitos;
  }

  return { gravar, transcrever, interpretar, normalizar, acharPeca, acharTipo, separar, wav, resumir };
})();
if (typeof window !== 'undefined') window.VOZ = VOZ;
if (typeof module !== 'undefined') module.exports = VOZ;
