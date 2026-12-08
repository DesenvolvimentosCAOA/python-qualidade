"""Fotos e videos enviados pelos formularios de evidencia (sem HTTP).

As funcoes de caminho e gravacao sao recebidas por parametro: cada modulo mantem as suas."""
from __future__ import annotations

import os


def arquivos_enviados(arquivos) -> list:
    """Descarta campos de arquivo vazios."""
    return [item for item in arquivos if item and (item.filename or '').strip()]


def tipo_aceito(arquivo) -> bool:
    """Imagem ou video (sem MIME informado tambem passa, como sempre foi)."""
    mime = (arquivo.mimetype or '').lower()
    return not mime or mime.startswith(('image/', 'video/'))


def salvar_midia(arquivo, pasta: str, nome_base: str, *, eh_video, extensao, proximo_caminho, gravar) -> str:
    """Grava no proximo nome livre (video vira .mp4) e devolve o nome do arquivo salvo."""
    mime = (arquivo.mimetype or '').lower()
    ext = '.mp4' if eh_video(arquivo.filename or '', mime) else extensao(arquivo.filename or '', mime)
    return os.path.basename(gravar(arquivo, proximo_caminho(pasta, nome_base, ext), mime))
