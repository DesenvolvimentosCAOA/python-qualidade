"""Endereço de rede do servidor, descoberto na hora (sem Flask e sem nada digitado à mão)."""
from __future__ import annotations

import os
import socket

LOOPBACK = ('127.', '169.254.', '0.')


def _valido(candidato: object) -> bool:
    texto = str(candidato or '').strip()
    return bool(texto) and not texto.startswith(LOOPBACK)


def ip_do_servidor(default: str = '127.0.0.1', *, env=None) -> str:
    """IPv4 que as outras máquinas usam para chegar neste servidor.

    Ordem: QAPP_PRODUCTION_HOST (se alguém quiser forçar) -> interface de saída da rede (nenhum pacote é enviado)
    -> endereços do nome da máquina -> `default`."""
    env = os.environ if env is None else env
    forcado = str(env.get('QAPP_PRODUCTION_HOST', '') or '').strip()
    if forcado:
        return forcado
    # Descobre qual interface o sistema usaria para sair; o UDP "connect" só consulta a tabela de rotas.
    for alvo in ('8.8.8.8', '10.255.255.255'):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sonda:
                sonda.connect((alvo, 80))
                candidato = sonda.getsockname()[0]
                if _valido(candidato):
                    return str(candidato).strip()
        except OSError:
            continue
    try:
        for _, _, _, _, endereco in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if _valido(endereco[0]):
                return str(endereco[0]).strip()
    except OSError:
        pass
    return default


if __name__ == '__main__':      # usado pelos scripts .ps1
    print(ip_do_servidor())
