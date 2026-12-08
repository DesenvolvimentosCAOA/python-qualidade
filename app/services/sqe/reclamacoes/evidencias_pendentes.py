"""SQE > Reclamações enviadas: quais evidências uma pendência aceita e como os arquivos se distribuem (sem HTTP)."""
from __future__ import annotations

from app.services.midia import arquivos_enviados


class EnvioInvalido(ValueError):
    """Recusa: a mensagem é mostrada ao usuário."""


def itens_selecionados(informados: list[str], pendentes: list[str], prefixos: dict, *, subparte: bool, normalizar) -> list[str]:
    """Tipos de evidência do envio. Sem escolha e com um único tipo pendente, usa esse."""
    selecionados = list(dict.fromkeys(item for item in (normalizar(bruto) for bruto in informados) if item))
    if not selecionados and len(pendentes) == 1:
        selecionados = [pendentes[0]]
    if not selecionados:
        raise EnvioInvalido('Selecione ao menos um tipo de evidência pendente para o envio.')
    if any(item not in pendentes or item not in prefixos for item in selecionados):
        raise EnvioInvalido('Há itens de evidência selecionados que não pertencem à pendência aberta.')
    if subparte and 'etiquetas' in selecionados:
        raise EnvioInvalido('Pendência inválida para Subparte: etiqueta não é uma categoria aceita.')
    return selecionados


def distribuir_arquivos(selecionados: list[str], campos: dict[str, str], obter) -> dict[str, list]:
    """`obter(campo)` devolve os arquivos do formulário; o campo genérico 'files' vale se os específicos vierem vazios."""
    por_item: dict[str, list] = {item: [] for item in selecionados}
    for campo, item in campos.items():
        if item in por_item:
            por_item[item].extend(arquivos_enviados(obter(campo)))
    genericos = arquivos_enviados(obter('files'))
    if genericos and not any(por_item.values()):
        for item in selecionados:
            por_item[item].extend(genericos)
    if not any(por_item.values()):
        raise EnvioInvalido('Selecione ao menos um arquivo para upload.')
    return por_item
