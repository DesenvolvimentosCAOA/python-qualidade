"""Eventos do app que iniciam Fluxos de Resposta (gatilho "Evento do app").

    from app.services.whatsapp import gatilhos
    gatilhos.disparar_em_segundo_plano('minha_chave', lambda: (contexto, envolvidos, referencia))

Chame DEPOIS do commit. Roda em segundo plano e nunca levanta exceção nem atrasa quem chamou. Sem a ponte
(servidor sem run.py, testes) não faz nada. Destinatários por fluxo: envolvidos do evento e/ou usuários fixos;
fora de produção, só administradores com número."""
from __future__ import annotations

import logging
import threading

from app.db_sqlite import get_conn
from app.schema import schema_whatsapp
from app.services.whatsapp import cliente as _cliente
from app.services.whatsapp import contextos as _contextos
from app.services.whatsapp import dados as _dados
from app.services.whatsapp import execucoes as _ex
from app.services.whatsapp.notificar import enviar_e_registrar, producao

log = logging.getLogger(__name__)


def destinatarios_do_fluxo(conn, fluxo: dict, envolvidos: list[int]) -> list[dict]:
    if not producao():
        return _dados.destinatarios(conn, somente_admins=True)
    matriculas = list(fluxo['destino_matriculas'])
    if fluxo['destino_envolvidos']:
        matriculas += [m for m in envolvidos if m not in matriculas]
    return _dados.destinatarios(conn, matriculas=matriculas)


def disparar(chave: str, contexto: dict, envolvidos: list[int], referencia: str) -> int:
    """Inicia os fluxos ativos do evento para cada destinatário. Devolve quantas execuções começaram."""
    schema_whatsapp.ensure_whatsapp()
    conn = get_conn('core')
    try:
        fluxos = [f for f in _dados.listar_fluxos(conn)
                  if f['ativo'] and f['etapas'] and f['tipo_gatilho'] == 'evento' and f['evento'] == chave]
        minutos = int(_dados.ler_config(conn)['sessao_minutos'] or 30)
        total = 0
        for fluxo in fluxos:
            for contato in destinatarios_do_fluxo(conn, fluxo, envolvidos):
                _id, mensagens = _ex.iniciar(conn, fluxo, telefone=contato['telefone'], matricula=contato['matricula'],
                                             nome=contato['nome'], contexto=contexto, referencia=referencia,
                                             minutos_padrao=minutos)
                for mensagem in mensagens:
                    enviar_e_registrar(conn, contato, mensagem, f'fluxo:{fluxo["id"]}')
                conn.commit()
                total += 1
        return total
    finally:
        conn.close()


def _tem_fluxo(chave: str) -> bool:
    schema_whatsapp.ensure_whatsapp()
    conn = get_conn('core')
    try:
        return any(f['ativo'] and f['tipo_gatilho'] == 'evento' and f['evento'] == chave for f in _dados.listar_fluxos(conn))
    finally:
        conn.close()


def disparar_em_segundo_plano(chave: str, montar_contexto) -> None:
    """`montar_contexto()` -> (contexto, envolvidos, referencia); só é chamado se houver fluxo ativo do evento."""
    if not _cliente.configurada():
        return

    def tarefa():
        try:
            if not _tem_fluxo(chave):
                return
            contexto, envolvidos, referencia = montar_contexto()
            if contexto:
                disparar(chave, contexto, envolvidos, referencia)
        except Exception:  # noqa: BLE001 - WhatsApp nunca derruba o fluxo de negócio
            log.exception('whatsapp: falha ao disparar fluxos do evento %s', chave)

    threading.Thread(target=tarefa, name=f'qapp-whatsapp-{chave}', daemon=True).start()


# ----- eventos do app -----

def auditoria_fechada(auditoria_id: int, *, automatico: bool = False) -> None:
    disparar_em_segundo_plano('auditoria_fechada',
                              lambda: _contextos.auditoria_fechada(auditoria_id, automatico=automatico))
