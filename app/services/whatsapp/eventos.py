"""Catálogo dos eventos do app usados pelo WhatsApp (passo a passo em docs/whatsapp.md).

Cada evento:
- `chave`      única e permanente (snake_case; nunca renomeie nem reutilize);
- `nome`, `descricao`;
- `variaveis`  {nome: descrição} que o disparo entrega e as mensagens usam como {nome};
- `fluxo`      True = pode iniciar Fluxos de Resposta (gatilho "Evento do app"); disparo por gatilhos.disparar();
- `notificacao` True = aparece em Notificações (texto simples); disparo por notificar.notificar(chave, texto).

Todo evento também entrega {nome} e {matricula} do destinatário.
"""
from __future__ import annotations

EVENTOS: tuple[dict, ...] = (
    {
        'chave': 'auditoria_fechada',
        'nome': 'Auditoria fechada',
        'descricao': 'Auditoria veicular fechada (manualmente ou no prazo da quinta 16h). Envolvidos: responsáveis '
                     'e qualidade dos defeitos e das ações da auditoria.',
        'fluxo': True,
        'notificacao': False,
        'variaveis': {
            'auditoria_id': 'Número da auditoria',
            'vin': 'VIN do veículo',
            'modelo': 'Modelo / versão',
            'data_auditoria': 'Data da auditoria (DD/MM/AAAA)',
            'fechamento': 'Manual ou automático (prazo)',
            'total_defeitos': 'Quantidade de defeitos ativos',
            'pontuacao': 'Soma dos pontos (score) dos defeitos',
            'defeitos': 'Lista resumida dos defeitos (peça, descrição, pontos)',
            'total_acoes': 'Quantidade de ações da auditoria',
            'acoes': 'Lista resumida das ações (tipo, responsável, prazo, status)',
        },
    },
)


def evento(chave: str) -> dict | None:
    return next((e for e in EVENTOS if e['chave'] == chave), None)


def eventos_de_fluxo() -> list[dict]:
    return [e for e in EVENTOS if e.get('fluxo')]


def eventos_de_notificacao() -> list[dict]:
    return [e for e in EVENTOS if e.get('notificacao', True)]
