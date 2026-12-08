"""API de notificações por WhatsApp para o resto do sistema.

    from app.services.whatsapp.notificar import notificar
    notificar('chave_do_evento', 'Texto da mensagem')

Nunca levanta exceção nem bloqueia quem chamou: sem ponte, evento desativado ou sem destinatário, só
registra e devolve 0. Fora de produção (servidor de testes) envia SOMENTE para administradores com número."""
from __future__ import annotations

import logging
import os

from app.db_sqlite import get_conn
from app.schema import schema_whatsapp
from app.services.whatsapp import cliente as _cliente
from app.services.whatsapp import dados as _dados

log = logging.getLogger(__name__)


def ambiente() -> str:
    return os.environ.get('QAPP_ENV') or os.environ.get('FLASK_ENV') or 'development'


def producao() -> bool:
    return ambiente() == 'production'


def enviar_e_registrar(conn, contato_ou_telefone, texto: str, origem: str) -> bool:
    """Põe na fila da ponte e registra no histórico. Devolve se entrou na fila."""
    telefone = contato_ou_telefone['telefone'] if isinstance(contato_ou_telefone, dict) else str(contato_ou_telefone)
    nome = contato_ou_telefone.get('nome', '') if isinstance(contato_ou_telefone, dict) else ''
    try:
        _cliente.enviar(telefone, texto, origem)
        status, ok = 'na fila', True
    except _cliente.PonteIndisponivel as exc:
        status, ok = f'falha: {exc}', False
    _dados.registrar_mensagem(conn, 'saida', telefone, texto, nome=nome, origem=origem, status=status)
    return ok


def notificar(chave: str, texto: str) -> int:
    """Envia `texto` aos destinatários configurados para o evento `chave`. Devolve quantos entraram na fila."""
    try:
        schema_whatsapp.ensure_whatsapp()
        conn = get_conn('core')
        try:
            config = _dados.notificacao(conn, chave)
            if config is None:
                log.warning('whatsapp: evento %s não está em app/services/whatsapp/eventos.py', chave)
                return 0
            if not config['ativo']:
                return 0
            if not producao():
                alvos = _dados.destinatarios(conn, somente_admins=True)
            elif config['destino'] == 'usuarios':
                alvos = _dados.destinatarios(conn, matriculas=config['matriculas'])
            else:
                alvos = _dados.destinatarios(conn)
            total = sum(1 for contato in alvos if enviar_e_registrar(conn, contato, texto, f'notificacao:{chave}'))
            conn.commit()
            return total
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - notificação nunca derruba quem chamou
        log.exception('whatsapp: falha ao notificar %s', chave)
        return 0
