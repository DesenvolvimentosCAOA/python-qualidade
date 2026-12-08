"""Sobe a ponte Node do WhatsApp junto com o servidor QAPP e processa as mensagens recebidas.

Chamado só pelo run.py (nunca pelo create_app: testes e scripts não iniciam WhatsApp). A ponte é processo filho,
ouve em 127.0.0.1 com token aleatório por execução e encerra sozinha quando o QAPP termina.
Cada ambiente tem sua sessão (instance/whatsapp/<ambiente>) e sua porta (produção 3101, demais 3102).
Desligar: QAPP_WHATSAPP=0. Outros: QAPP_WHATSAPP_PORT, QAPP_NODE_EXE."""
from __future__ import annotations

import atexit
import logging
import os
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

from app import paths
from app.db_sqlite import get_conn
from app.schema import schema_whatsapp
from app.services.whatsapp import cliente as _cliente
from app.services.whatsapp import dados as _dados
from app.services.whatsapp import fluxos as _fluxos
from app.services.whatsapp.notificar import ambiente, enviar_e_registrar, producao

log = logging.getLogger(__name__)
INTERVALO_LEITURA = 2.0
_estado = {'processo': None, 'iniciado': False, 'erro': ''}


def node_exe() -> str:
    candidatos = [os.environ.get('QAPP_NODE_EXE'), shutil.which('node'),
                  r'C:\Program Files\nodejs\node.exe']
    return next((c for c in candidatos if c and Path(c).is_file()), '')


def info() -> dict:
    """Estado do processo (para a tela de conexão)."""
    proc = _estado['processo']
    return {'iniciado': _estado['iniciado'], 'rodando': bool(proc and proc.poll() is None), 'erro': _estado['erro'],
            'ambiente': ambiente(), 'producao': producao(), 'porta': os.environ.get('QAPP_WA_PORT', '')}


def _desligado() -> bool:
    return str(os.environ.get('QAPP_WHATSAPP', '1')).strip().lower() in {'0', 'false', 'off', 'no'}


def _abrir_processo() -> None:
    node = node_exe()
    pasta = Path(paths.WHATSAPP_DIR)
    if not node:
        _estado['erro'] = 'Node.js não encontrado (instale pelo wheelhouse; veja docs/whatsapp.md).'
        return
    if not (pasta / 'node_modules' / 'baileys').is_dir():
        _estado['erro'] = 'Dependências da ponte ausentes: rode scripts/instalar_whatsapp.ps1.'
        return
    sessao = Path(paths.WHATSAPP_SESSAO_DIR) / ambiente()
    sessao.mkdir(parents=True, exist_ok=True)
    logs = Path(paths.ROOT) / 'logs'
    logs.mkdir(exist_ok=True)
    env = dict(os.environ, QAPP_WA_AUTH_DIR=str(sessao / 'sessao'), QAPP_WA_PARENT_PID=str(os.getpid()))
    saida = open(logs / f'whatsapp_{ambiente()}.log', 'a', encoding='utf-8')   # fica aberto enquanto o filho vive
    _estado['processo'] = subprocess.Popen(
        [node, str(pasta / 'server.mjs')], cwd=str(pasta), env=env, stdout=saida, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    _estado['erro'] = ''
    log.info('WhatsApp: ponte iniciada (pid %s, porta %s).', _estado['processo'].pid, os.environ['QAPP_WA_PORT'])


def _encerrar() -> None:
    proc = _estado['processo']
    if proc and proc.poll() is None:
        proc.terminate()


def processar_recebida(conn, mensagem: dict) -> None:
    telefone = mensagem.get('telefone') or ''
    texto = mensagem.get('texto') or ''
    _dados.registrar_mensagem(conn, 'entrada', telefone or mensagem.get('jid', ''), texto, nome=mensagem.get('nome', ''))
    for resposta in _fluxos.responder(conn, telefone, texto, producao=producao()):
        enviar_e_registrar(conn, mensagem.get('jid') or telefone, resposta, 'resposta_automatica')


def _laco() -> None:
    ultima_tentativa = time.monotonic()
    while True:
        time.sleep(INTERVALO_LEITURA)
        try:
            proc = _estado['processo']
            if proc is not None and proc.poll() is not None and time.monotonic() - ultima_tentativa > 30:
                log.warning('WhatsApp: ponte parou (código %s); reiniciando.', proc.returncode)
                ultima_tentativa = time.monotonic()
                _abrir_processo()
                continue
            if proc is None or proc.poll() is not None:
                continue
            mensagens = _cliente.caixa_de_entrada()
            if not mensagens:
                continue
            conn = get_conn('core')
            try:
                for mensagem in mensagens:
                    processar_recebida(conn, mensagem)
                    conn.commit()
            finally:
                conn.close()
        except _cliente.PonteIndisponivel:
            continue
        except Exception:  # noqa: BLE001 - o laço não pode morrer
            log.exception('WhatsApp: falha ao processar mensagens')


def iniciar() -> None:
    """Inicia a ponte e o leitor de mensagens (uma vez por processo). Falhas só vão para o log."""
    if _estado['iniciado'] or _desligado():
        return
    _estado['iniciado'] = True
    try:
        schema_whatsapp.ensure_whatsapp()
        os.environ['QAPP_WA_PORT'] = os.environ.get('QAPP_WHATSAPP_PORT') or ('3101' if producao() else '3102')
        os.environ['QAPP_WA_TOKEN'] = secrets.token_urlsafe(24)
        _abrir_processo()
        atexit.register(_encerrar)
        threading.Thread(target=_laco, name='qapp-whatsapp', daemon=True).start()
    except Exception as exc:  # noqa: BLE001 - WhatsApp nunca impede o QAPP de subir
        _estado['erro'] = str(exc)
        log.exception('WhatsApp: não foi possível iniciar a ponte')
