// Ponte local QAPP <-> WhatsApp (Baileys, conexao por QR Code; nao oficial).
//
// Iniciada pelo run.py (app/services/whatsapp/runtime.py) como processo filho; encerra sozinha quando o
// processo do QAPP termina. Ouve SOMENTE em 127.0.0.1 e exige o cabecalho x-qapp-token.
// Regras (quem recebe, fluxos, respostas) ficam no QAPP; aqui so conectar, enviar com limite e receber.
//
// Variaveis: QAPP_WA_PORT, QAPP_WA_TOKEN, QAPP_WA_AUTH_DIR, QAPP_WA_PARENT_PID,
//            QAPP_WA_INTERVALO_MS (padrao 4000), QAPP_WA_MAX_POR_MINUTO (padrao 8).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import makeWASocket, { Browsers, DisconnectReason, useMultiFileAuthState } from 'baileys';
import pino from 'pino';
import QRCode from 'qrcode';

const PORT = Number(process.env.QAPP_WA_PORT || 3101);
const TOKEN = String(process.env.QAPP_WA_TOKEN || '');
const AUTH_DIR = path.resolve(process.env.QAPP_WA_AUTH_DIR || './sessao');
const PARENT_PID = Number(process.env.QAPP_WA_PARENT_PID || 0);
const INTERVALO_MS = Math.max(Number(process.env.QAPP_WA_INTERVALO_MS || 4000), 1000);
const MAX_POR_MINUTO = Math.max(Number(process.env.QAPP_WA_MAX_POR_MINUTO || 8), 1);
const MAX_FILA = 500;
const MAX_INBOX = 500;

if (!TOKEN) {
  console.error('[whatsapp] QAPP_WA_TOKEN ausente: encerrando.');
  process.exit(2);
}

const logger = pino({ level: process.env.QAPP_WA_LOG_LEVEL || 'warn' });
const estado = { status: 'iniciando', qr: null, numero: '', nome: '', ultimoErro: '', desde: new Date().toISOString() };
const fila = [];          // {jid, texto, origem}
const enviosRecentes = []; // timestamps (ms) dos envios do ultimo minuto
let ultimoEnvio = 0;
let inbox = [];
let sock = null;
let reconectarTimer = null;

function mudarStatus(status, extra = {}) {
  Object.assign(estado, { status, desde: new Date().toISOString() }, extra);
}

function apagarSessao() {
  fs.rmSync(AUTH_DIR, { recursive: true, force: true });
}

function jidDoNumero(valor) {
  const texto = String(valor || '').trim();
  if (texto.includes('@')) return texto;
  const digitos = texto.replace(/\D/g, '');
  return digitos ? `${digitos}@s.whatsapp.net` : '';
}

function numeroDoJid(jid) {
  const texto = String(jid || '');
  return texto.endsWith('@s.whatsapp.net') ? texto.split('@')[0].split(':')[0] : '';
}

function textoDaMensagem(m) {
  const msg = m.message || {};
  return (msg.conversation || msg.extendedTextMessage?.text || msg.buttonsResponseMessage?.selectedDisplayText
    || msg.listResponseMessage?.title || msg.imageMessage?.caption || '').trim();
}

async function telefoneDoRemetente(key) {
  // Baileys 7 pode entregar o remetente como LID (@lid); o telefone vem no campo alternativo ou no mapeamento.
  for (const jid of [key.remoteJid, key.remoteJidAlt, key.senderPn, key.participantAlt]) {
    const numero = numeroDoJid(jid);
    if (numero) return numero;
  }
  try {
    const pn = await sock?.signalRepository?.lidMapping?.getPNForLID?.(key.remoteJid);
    return numeroDoJid(pn);
  } catch {
    return '';
  }
}

async function conectar() {
  clearTimeout(reconectarTimer);
  fs.mkdirSync(AUTH_DIR, { recursive: true });
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  mudarStatus('conectando', { qr: null });
  sock = makeWASocket({ auth: state, logger, browser: Browsers.windows('QAPP'), markOnlineOnConnect: false,
    syncFullHistory: false });
  const atual = sock;
  sock.ev.on('creds.update', saveCreds);
  sock.ev.on('connection.update', async ({ connection, lastDisconnect, qr }) => {
    if (atual !== sock) return;
    if (qr) {
      mudarStatus('qr', { qr: await QRCode.toDataURL(qr, { margin: 1, width: 280 }) });
    }
    if (connection === 'open') {
      const id = sock.user?.id || '';
      mudarStatus('conectado', { qr: null, numero: numeroDoJid(id.replace(/:\d+@/, '@')) || id.split(/[:@]/)[0],
        nome: sock.user?.name || '', ultimoErro: '' });
    } else if (connection === 'close') {
      const codigo = lastDisconnect?.error?.output?.statusCode;
      const deslogado = codigo === DisconnectReason.loggedOut;
      mudarStatus('desconectado', { qr: null, ultimoErro: lastDisconnect?.error?.message || '' });
      if (deslogado) apagarSessao();
      reconectarTimer = setTimeout(() => conectar().catch(registrarErro), deslogado ? 1000 : 5000);
    }
  });
  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    if (type !== 'notify') return;
    for (const m of messages || []) {
      const jid = m.key?.remoteJid || '';
      if (m.key?.fromMe || !jid || jid.endsWith('@g.us') || jid === 'status@broadcast' || jid.endsWith('@newsletter')) continue;
      const texto = textoDaMensagem(m);
      if (!texto) continue;
      inbox.push({ jid, telefone: await telefoneDoRemetente(m.key), nome: m.pushName || '', texto,
        recebida_em: new Date((Number(m.messageTimestamp) || Date.now() / 1000) * 1000).toISOString() });
      if (inbox.length > MAX_INBOX) inbox = inbox.slice(-MAX_INBOX);
    }
  });
}

function registrarErro(err) {
  estado.ultimoErro = String(err?.message || err);
  logger.error({ err }, 'falha no WhatsApp');
  clearTimeout(reconectarTimer);
  reconectarTimer = setTimeout(() => conectar().catch(registrarErro), 10000);
}

// Fila de envio: no minimo INTERVALO_MS entre mensagens e no maximo MAX_POR_MINUTO por minuto.
async function processarFila() {
  try {
    const agora = Date.now();
    while (enviosRecentes.length && agora - enviosRecentes[0] >= 60000) enviosRecentes.shift();
    if (!fila.length || estado.status !== 'conectado' || !sock) return;
    if (agora - ultimoEnvio < INTERVALO_MS || enviosRecentes.length >= MAX_POR_MINUTO) return;
    const item = fila.shift();
    ultimoEnvio = agora;
    enviosRecentes.push(agora);
    try {
      await sock.sendMessage(item.jid, { text: item.texto });
    } catch (err) {
      estado.ultimoErro = `Envio para ${item.jid}: ${err?.message || err}`;
    }
  } finally {
    setTimeout(processarFila, 500);
  }
}

function lerCorpo(req) {
  return new Promise((resolve, reject) => {
    let dados = '';
    req.on('data', (parte) => {
      dados += parte;
      if (dados.length > 64 * 1024) reject(new Error('corpo grande demais'));
    });
    req.on('end', () => {
      try { resolve(dados ? JSON.parse(dados) : {}); } catch (err) { reject(err); }
    });
    req.on('error', reject);
  });
}

function responder(res, codigo, corpo) {
  res.writeHead(codigo, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(corpo));
}

const servidor = http.createServer(async (req, res) => {
  if (req.headers['x-qapp-token'] !== TOKEN) return responder(res, 401, { ok: false, error: 'token invalido' });
  const rota = `${req.method} ${(req.url || '').split('?')[0]}`;
  try {
    if (rota === 'GET /status') {
      return responder(res, 200, { ok: true, ...estado, fila: fila.length, enviadas_ultimo_minuto: enviosRecentes.length,
        intervalo_ms: INTERVALO_MS, max_por_minuto: MAX_POR_MINUTO });
    }
    if (rota === 'POST /send') {
      const corpo = await lerCorpo(req);
      const jid = jidDoNumero(corpo.jid || corpo.para);
      const texto = String(corpo.texto || '').slice(0, 4000);
      if (!jid || !texto.trim()) return responder(res, 400, { ok: false, error: 'destino e texto obrigatorios' });
      if (fila.length >= MAX_FILA) return responder(res, 429, { ok: false, error: 'fila cheia' });
      fila.push({ jid, texto, origem: String(corpo.origem || '') });
      return responder(res, 200, { ok: true, posicao: fila.length });
    }
    if (rota === 'GET /inbox') {
      const mensagens = inbox;
      inbox = [];
      return responder(res, 200, { ok: true, mensagens });
    }
    if (rota === 'POST /logout') {
      try { await sock?.logout(); } catch { /* ja desconectado */ }
      apagarSessao();
      fila.length = 0;
      mudarStatus('desconectado', { numero: '', nome: '' });
      setTimeout(() => conectar().catch(registrarErro), 1000);
      return responder(res, 200, { ok: true });
    }
    if (rota === 'POST /reconnect') {
      try { sock?.end(undefined); } catch { /* ignora */ }
      setTimeout(() => conectar().catch(registrarErro), 500);
      return responder(res, 200, { ok: true });
    }
    return responder(res, 404, { ok: false, error: 'rota inexistente' });
  } catch (err) {
    return responder(res, 500, { ok: false, error: String(err?.message || err) });
  }
});

servidor.listen(PORT, '127.0.0.1', () => {
  console.log(`[whatsapp] ponte em http://127.0.0.1:${PORT} (sessao: ${AUTH_DIR})`);
  conectar().catch(registrarErro);
  processarFila();
});
servidor.on('error', (err) => {
  console.error(`[whatsapp] falha ao abrir a porta ${PORT}: ${err.message}`);
  process.exit(3);
});

// Encerra junto com o QAPP (o processo pai).
if (PARENT_PID) {
  setInterval(() => {
    try { process.kill(PARENT_PID, 0); } catch { process.exit(0); }
  }, 5000).unref();
}
