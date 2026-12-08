"""Regras especiais de acesso (capacidades) definidas na matriz de acessos, sem Flask.

Uma capacidade é uma decisão que não é "abrir uma página": ver todas as pendências, atender pedidos de Sub-Partes,
cancelar ID após o relatório etc. Cada uma aparece na tela Usuários › Acessos (sistema "Regras especiais") e pode ser
liberada por global, setor+cargo, cargo, estação ou usuário, como qualquer página. Estação ADMINISTRADOR tem todas.

Quem manda é só a matriz. Os serviços chamam `pode(profile, chave)`; o perfil carrega `capacidades` já calculadas por
`app/access_control.get_profile_and_permissions`. Perfil montado à mão, sem esse campo, só tem a regra se for administrador."""
from __future__ import annotations

SISTEMA = 'capacidades'
SISTEMA_TITULO = 'Regras especiais'
MENU = 'Regras especiais'

PENDENCIAS_GERIR = 'pendencias_gerir_todas'
PEDIDOS_SUBPARTES = 'pedidos_subpartes_gerir'
RECLAMACOES_VER_TODAS = 'reclamacoes_ver_todas'
RECLAMACOES_VER_BASICOS = 'reclamacoes_ver_registros_basicos'
RECLAMACOES_CANCELAR_APOS_RELATORIO = 'reclamacoes_cancelar_apos_relatorio'
IDF_PRE_FECHAMENTO_GESTAO = 'idf_pre_fechamento_gestao'
PARADAS_EXCLUIR = 'paradas_excluir'

# chave -> rótulo (é o nome da "página" na matriz) e descrição.
CAPACIDADES: dict[str, dict] = {
    PENDENCIAS_GERIR: {
        'label': 'Pendências: gerir todas (SQE e Logística)',
        'descricao': 'Ver e tratar as pendências de qualquer registro, e receber o aviso de pendências abertas no sino.',
    },
    PEDIDOS_SUBPARTES: {
        'label': 'Sub-Partes: ver e atender todos os pedidos',
        'descricao': 'Abrir a fila de pedidos de Sub-Partes, atender e cancelar; recebe o aviso no sino.',
    },
    RECLAMACOES_VER_TODAS: {
        'label': 'Reclamações enviadas: ver registros de todos',
        'descricao': 'Ver as reclamações enviadas de qualquer colaborador (SQE e Logística), não só as próprias.',
    },
    RECLAMACOES_VER_BASICOS: {
        'label': 'Reclamações enviadas SQE: ver também as de usuários sem estação',
        'descricao': 'Além das próprias, vê as reclamações enviadas por usuários que não têm estação definida.',
    },
    RECLAMACOES_CANCELAR_APOS_RELATORIO: {
        'label': 'Reclamações SQE: cancelar ID após o relatório',
        'descricao': 'Cancelar um ID que já entrou em relatório e tratar qualquer ID na tela de cancelamento.',
    },
    IDF_PRE_FECHAMENTO_GESTAO: {
        'label': 'IDF pré-fechamento: ações de gestão',
        'descricao': 'Além de poder interagir com a página, executar as ações de gestão do pré-fechamento.',
    },
    PARADAS_EXCLUIR: {
        'label': 'Paradas de Linha: excluir registros',
        'descricao': 'Excluir paradas (precisa também poder ver a página de Paradas).',
    },
}


def pode(profile: dict, chave: str) -> bool:
    """Perfil tem a capacidade? Administrador sempre; senão o que a matriz liberou (`profile['capacidades']`)."""
    if chave not in CAPACIDADES:
        raise KeyError(chave)
    return bool(profile.get('is_admin')) or chave in (profile.get('capacidades') or ())


def capacidades_de(perms: dict, profile: dict, user_can_access) -> frozenset:
    """Chaves liberadas pela matriz de permissões já calculada (`user_can_access` vem do motor de acessos)."""
    return frozenset(
        chave for chave, info in CAPACIDADES.items()
        if user_can_access(profile, perms, SISTEMA, MENU, info['label'], False)
    )


def nav_acessos() -> dict:
    """Mesmo formato do NAV_CONFIG, só para a tela de Acessos listar as regras especiais."""
    return {SISTEMA: [{'title': MENU, 'items': [{'text': i['label'], 'title': i['descricao']} for i in CAPACIDADES.values()]}]}
