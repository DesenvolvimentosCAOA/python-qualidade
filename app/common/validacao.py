"""Conferencias de formulario repetidas entre modulos. `erro` e a excecao que a rota trata."""
from __future__ import annotations


def exigir(dados: dict, regras, *, erro: type[Exception] = ValueError) -> None:
    """`regras` = [(campo, mensagem)], conferidas na ordem; vazio recusa."""
    for campo, mensagem in regras:
        if not dados.get(campo):
            raise erro(mensagem)


MSG_QUANTIDADE_ZERO = 'Quantidade deve ser maior que zero.'


def primeira_falha(regras) -> str | None:
    """`regras` = [(ok, mensagem)]; devolve a mensagem da primeira que falhou."""
    return next((mensagem for ok, mensagem in regras if not ok), None)


def quantidade_positiva(bruto, *, erro: type[Exception] = ValueError) -> int:
    try:
        valor = int(bruto)
    except Exception:
        raise erro('Quantidade inválida.') from None
    if valor <= 0:
        raise erro(MSG_QUANTIDADE_ZERO)
    return valor
