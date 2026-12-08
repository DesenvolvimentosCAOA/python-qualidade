"""Cliente HTTP da ponte Node do WhatsApp (só 127.0.0.1, cabeçalho x-qapp-token).

Porta e token vêm de QAPP_WA_PORT/QAPP_WA_TOKEN, definidos pelo runtime ao iniciar a ponte no mesmo processo.
Sem ponte (servidor iniciado sem run.py, Node ausente), as funções levantam PonteIndisponivel."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

TIMEOUT = 5


class PonteIndisponivel(RuntimeError):
    pass


def configurada() -> bool:
    return bool(os.environ.get('QAPP_WA_PORT') and os.environ.get('QAPP_WA_TOKEN'))


def _chamar(metodo: str, caminho: str, corpo: dict | None = None) -> dict:
    if not configurada():
        raise PonteIndisponivel('Serviço WhatsApp não iniciado neste servidor (veja docs/whatsapp.md).')
    url = f"http://127.0.0.1:{int(os.environ['QAPP_WA_PORT'])}{caminho}"
    dados = json.dumps(corpo or {}).encode('utf-8') if metodo == 'POST' else None
    req = urllib.request.Request(url, data=dados, method=metodo, headers={
        'x-qapp-token': os.environ['QAPP_WA_TOKEN'], 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as exc:
        try:
            erro = json.loads(exc.read().decode('utf-8')).get('error')
        except Exception:  # noqa: BLE001
            erro = ''
        raise PonteIndisponivel(erro or f'Serviço WhatsApp respondeu {exc.code}.') from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise PonteIndisponivel('Serviço WhatsApp não está respondendo (iniciando ou parado).') from exc


def status() -> dict:
    return _chamar('GET', '/status')


def enviar(destino: str, texto: str, origem: str = '') -> dict:
    """Coloca na fila da ponte (que respeita 4 s entre envios e no máximo 8 por minuto)."""
    chave = 'jid' if '@' in destino else 'para'
    return _chamar('POST', '/send', {chave: destino, 'texto': texto, 'origem': origem})


def caixa_de_entrada() -> list[dict]:
    return _chamar('GET', '/inbox').get('mensagens') or []


def desconectar() -> dict:
    return _chamar('POST', '/logout')


def reconectar() -> dict:
    return _chamar('POST', '/reconnect')
