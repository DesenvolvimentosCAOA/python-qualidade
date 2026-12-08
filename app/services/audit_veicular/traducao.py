"""Auditoria veicular: tradução do que as pessoas digitam (PT, EN e 中文), feita neste computador (nenhum texto sai pela rede).

Mesmo motor do LibreTranslate/Argos (CTranslate2 + SentencePiece) com os modelos OPUS-MT que `scripts/instalar_traducao_audit.py`
grava em `instance/audit_veicular_modelos/traducao` (override `QAPP_AUDIT_TRADUCAO_DIR`). É opcional: sem as bibliotecas ou sem os modelos o módulo
funciona igual e só deixa de traduzir. O texto original nunca é alterado no banco; as traduções ficam em `traducao_cache`."""
from __future__ import annotations

import functools
import os
import re
import textwrap
import threading
from pathlib import Path

from app import paths
from app.services.audit_veicular import regras

IDIOMAS = ('pt', 'en', 'zh')
PARES = ('pt-en', 'en-pt', 'zh-en', 'en-zh')   # entre português e chinês passa pelo inglês
CHINES = re.compile(r'[㐀-鿿]')
FRASES = re.compile(r'(?<=[.!?;])\s+|(?<=[。！？；])')
TEM_LETRAS = re.compile(r'[A-Za-zÀ-ÿ㐀-鿿]{2}')
INGLES = set('the and of to is are was were with without on in at not for this that it be has have been '
             'door paint scratch dent gap loose missing broken noise damage check replace repair'.split())
PORTUGUES = set('o a os as de do da dos das e em no na nos nas com sem para por um uma que nao foi esta '
                'porta pintura risco amassado folga solto falta quebrado ruido dano verificar trocar'.split())
LIMITE_TEXTO = 8000
TEXTOS_LIVRES = '''SELECT nota AS t FROM defeito UNION SELECT problema FROM naked_test UNION SELECT contencao FROM acao
    UNION SELECT descricao FROM acao UNION SELECT evidencia FROM acao UNION SELECT comentario FROM acao_evento
    UNION SELECT texto FROM rascunho_defeito UNION SELECT descricao FROM defeito'''
_modelos, _trava = {}, threading.Lock()


def pasta() -> Path:
    return Path(os.environ.get('QAPP_AUDIT_TRADUCAO_DIR') or paths.AUDIT_VEICULAR_TRADUCAO_DIR)


def idioma_de(texto: str) -> str:
    if CHINES.search(texto):
        return 'zh'
    t = texto.lower()
    if re.search(r'[áàâãéêíóôõúç]', t):
        return 'pt'
    palavras = re.findall(r'[a-z]+', t)
    return 'en' if sum(p in INGLES for p in palavras) > sum(p in PORTUGUES for p in palavras) else 'pt'


def disponivel() -> bool:
    try:
        import ctranslate2, sentencepiece  # noqa: F401, E401
    except ImportError:
        return False
    return all((pasta() / par / 'model.bin').is_file() for par in PARES)


def _modelo(par: str):
    if par not in _modelos:
        import ctranslate2
        import sentencepiece
        dir_ = pasta() / par
        _modelos[par] = (ctranslate2.Translator(str(dir_), device='cpu'), sentencepiece.SentencePieceProcessor(model_file=str(dir_ / 'sentencepiece.model')))
    return _modelos[par]


def _passo(frases, origem, destino):
    tradutor, pedacos = _modelo(f'{origem}-{destino}')
    resultado = tradutor.translate_batch([pedacos.encode(f, out_type=str) for f in frases], beam_size=4, max_decoding_length=512, repetition_penalty=1.2)
    return [''.join(r.hypotheses[0]).replace('▁', ' ').strip() for r in resultado]


def _linha(linha: str, origem: str, destino: str) -> str:
    # textos todos em maiúsculas (comuns no chão de fábrica) confundem o modelo; frase enorme é partida
    frases = [p.lower() if p.isupper() else p for f in FRASES.split(linha.strip()) for p in textwrap.wrap(f, 400)]
    if not frases:
        return ''
    frases = _passo(frases, origem, destino) if 'en' in (origem, destino) else _passo(_passo(frases, origem, 'en'), 'en', destino)
    return ('' if destino == 'zh' else ' ').join(frases)


def precisa(texto: str, destino: str) -> bool:
    """True se o texto pede tradução para esse idioma (não está nele e tem palavras)."""
    return idioma_de(texto) != destino and bool(TEM_LETRAS.search(texto))


@functools.lru_cache(maxsize=2000)
def traduzir(texto: str, destino: str):
    """A tradução, ou None se o texto já está no idioma pedido ou não tem o que traduzir."""
    origem = idioma_de(texto)
    if origem == destino or not TEM_LETRAS.search(texto):
        return None
    with _trava:                                # um texto por vez: o modelo já usa vários núcleos
        saida = '\n'.join(_linha(linha, origem, destino) for linha in texto.split('\n'))
    if not saida.strip() or '<unk>' in saida or saida.strip().lower() == texto.strip().lower():
        return None                             # na dúvida, fica o original
    return saida


# --------------------------------------------------------------------------- cache no banco
def traduzir_guardando(conn, texto: str, destino: str, *, funcao=None):
    """A tradução (do cache ou feita agora e guardada). `traduzido` nulo = o texto já está no idioma ou não há o que traduzir."""
    linha = conn.execute('SELECT traduzido FROM traducao_cache WHERE texto = ? AND idioma = ?', (texto, destino)).fetchone()
    if linha:
        return linha['traduzido']
    resultado = (funcao or traduzir)(texto, destino) if precisa(texto, destino) else None
    conn.execute('INSERT OR IGNORE INTO traducao_cache (texto, idioma, traduzido, criado_em) VALUES (?, ?, ?, ?)', (texto, destino, resultado, regras.agora_iso()))
    return resultado


def textos_pendentes(conn) -> list[tuple[str, str]]:
    """Pares (texto, idioma) dos textos digitados que ainda não foram traduzidos."""
    feitos = {(r['texto'], r['idioma']) for r in conn.execute('SELECT texto, idioma FROM traducao_cache')}
    pendentes = []
    for r in conn.execute(f"SELECT DISTINCT t FROM ({TEXTOS_LIVRES}) WHERE t IS NOT NULL AND TRIM(t) <> ''"):
        t = r['t'].strip()
        if len(t) <= LIMITE_TEXTO:
            pendentes += [(t, d) for d in IDIOMAS if (t, d) not in feitos and precisa(t, d)]
    return pendentes
