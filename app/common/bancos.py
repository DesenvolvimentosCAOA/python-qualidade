"""Conferencias de banco que so precisam rodar uma vez por execucao do app."""
from __future__ import annotations

import os

from app.db_sqlite import get_db_path

_FEITAS: set[tuple[str, str]] = set()


def uma_vez_por_banco(nome: str, bind: str, funcao) -> None:
    """Roda `funcao` na primeira chamada; repete se o arquivo do banco mudar ou sumir."""
    caminho = get_db_path(bind)
    if (nome, caminho) in _FEITAS and os.path.exists(caminho):
        return
    funcao()
    _FEITAS.add((nome, caminho))
