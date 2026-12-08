"""Estações do usuário (sem Flask): a terceira peça do cadastro, junto de setor e cargo.

Uma pessoa pode ter várias estações. O valor gravado em `usuarios.Estacao` é a lista separada por vírgula
("BODY, TRIM"). `ADMINISTRADOR` dá acesso total (substitui o antigo nível de administrador) e `PENDENTE` marca o
registro público que ainda espera aprovação; os dois não aparecem como estação de trabalho."""
from __future__ import annotations

import unicodedata

ADMINISTRADOR = 'ADMINISTRADOR'
PENDENTE = 'PENDENTE'
SEPARADOR = ', '

# Estações de trabalho por setor (o setor aparece na tela de cadastro; setores fora daqui não têm estação).
PADRAO_POR_SETOR: dict[str, tuple[str, ...]] = {
    'QUALIDADE QA': ('BODY', 'PAINT', 'TRIM', 'FAI', 'PDI', 'GALPÃO', 'STAFF'),
}
# Carga inicial da tabela `catalogo_estacao`; depois dela vale o banco (ver `definir`).
ESTACOES_POR_SETOR: dict[str, tuple[str, ...]] = dict(PADRAO_POR_SETOR)
ESTACOES_DE_TRABALHO = tuple(dict.fromkeys(e for lista in ESTACOES_POR_SETOR.values() for e in lista))
ESTACOES_VALIDAS = ESTACOES_DE_TRABALHO + (ADMINISTRADOR, PENDENTE)


def _chave(valor: object) -> str:
    texto = unicodedata.normalize('NFD', str(valor or '')).encode('ascii', 'ignore').decode('ascii')
    return ' '.join(texto.upper().split())


_CANONICAS = {_chave(e): e for e in ESTACOES_VALIDAS}


def definir(por_setor: dict[str, tuple[str, ...]], inativas: tuple[str, ...] = ()) -> None:
    """Troca o catálogo em memória (vindo do banco). Estação inativa deixa de ser oferecida, mas continua reconhecida
    em `separar`, para não apagar a estação de quem já a tem."""
    global ESTACOES_DE_TRABALHO, ESTACOES_VALIDAS, _CANONICAS
    ESTACOES_POR_SETOR.clear()
    ESTACOES_POR_SETOR.update({_chave(s): tuple(e) for s, e in por_setor.items()})
    ESTACOES_DE_TRABALHO = tuple(dict.fromkeys(e for lista in ESTACOES_POR_SETOR.values() for e in lista))
    ESTACOES_VALIDAS = ESTACOES_DE_TRABALHO + (ADMINISTRADOR, PENDENTE)
    _CANONICAS = {_chave(e): e for e in (*ESTACOES_VALIDAS, *inativas)}


def restaurar_padrao() -> None:
    definir(PADRAO_POR_SETOR)


def separar(texto: object) -> list[str]:
    """'body, TRIM;Galpao' -> ['BODY', 'TRIM', 'GALPÃO']; só entram estações conhecidas, sem repetir."""
    brutos = str(texto or '').replace(';', ',').replace('|', ',').split(',')
    return list(dict.fromkeys(_CANONICAS[c] for c in (_chave(b) for b in brutos) if c in _CANONICAS))


def normalizar(valor: object) -> list[str]:
    """Lista ou texto -> estações canônicas. Levanta ValueError para estação que não existe."""
    itens = valor if isinstance(valor, (list, tuple, set)) else str(valor or '').replace(';', ',').split(',')
    resultado: list[str] = []
    for item in itens:
        chave = _chave(item)
        if not chave:
            continue
        if chave not in _CANONICAS:
            raise ValueError(f'Estação inválida: {str(item).strip()}. Use {", ".join(ESTACOES_DE_TRABALHO)} ou {ADMINISTRADOR}.')
        if _CANONICAS[chave] not in resultado:
            resultado.append(_CANONICAS[chave])
    return resultado


def juntar(estacoes) -> str:
    return SEPARADOR.join(estacoes or [])


def tem(texto: object, estacao: str) -> bool:
    return estacao in separar(texto)


def do_setor(setor: object) -> tuple[str, ...]:
    return ESTACOES_POR_SETOR.get(_chave(setor), ())
