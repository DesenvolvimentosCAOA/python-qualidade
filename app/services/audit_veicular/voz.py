"""Auditoria veicular: transcrição de voz feita neste computador (o áudio nunca sai pela rede e nunca é gravado em disco).

Usa o Whisper small (faster-whisper + CTranslate2), instalado por `scripts/instalar_voz_audit.py` em `instance/audit_veicular_modelos/voz/small`
(override `QAPP_AUDIT_VOZ_DIR`). É opcional: sem a biblioteca ou sem o modelo o módulo funciona igual e só deixa de transcrever.
O navegador manda um WAV de 16 kHz, mono, 16 bits (veja static/js/audit_veicular/voz.js)."""
from __future__ import annotations

import os
import re
import struct
import sys
import threading
from pathlib import Path

from app import paths

TAXA = 16000
MAX_SEGUNDOS = 60                      # um defeito falado cabe em bem menos que isso
IDIOMAS = ('pt', 'en', 'zh')
ARQUIVOS_MODELO = ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt')
_modelo, _trava = None, threading.Lock()


class AudioInvalido(ValueError):
    pass


def pasta() -> Path:
    return Path(os.environ.get('QAPP_AUDIT_VOZ_DIR') or paths.AUDIT_VEICULAR_VOZ_DIR)


def disponivel() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except Exception:                      # ImportError, ou erro ao carregar as DLLs do ctranslate2/onnxruntime
        return False
    return all((pasta() / n).is_file() for n in ARQUIVOS_MODELO)


def motivo() -> str:
    """'' se a voz está pronta; senão, o que falta (para a tela mostrar em vez de esconder o botão)."""
    try:
        import faster_whisper  # noqa: F401
    except Exception as exc:
        py = sys.executable
        return (f'O Python que roda o QAPP ({py}) não consegue carregar o faster-whisper ({type(exc).__name__}: {exc}). '
                f'Instale nesse mesmo Python: "{py}" -m pip install --no-index --find-links wheelhouse -r requirements.txt')
    faltam = [n for n in ARQUIVOS_MODELO if not (pasta() / n).is_file()]
    if faltam:
        return f'Faltam arquivos do modelo de voz em {pasta()} ({", ".join(faltam)}). Rode: python scripts/instalar_voz_audit.py'
    return ''


def ler_wav(dados: bytes):
    """Confere o cabeçalho e devolve as amostras (float32, -1..1). Só aceita 16 kHz, mono, 16 bits."""
    if len(dados) < 44 or dados[:4] != b'RIFF' or dados[8:12] != b'WAVE':
        raise AudioInvalido('O áudio não é um arquivo WAV.')
    pos, formato, pcm = 12, None, None
    while pos + 8 <= len(dados):
        nome, tam = dados[pos:pos + 4], struct.unpack('<I', dados[pos + 4:pos + 8])[0]
        corpo = dados[pos + 8:pos + 8 + tam]
        if nome == b'fmt ' and len(corpo) >= 16:
            formato = struct.unpack('<HHIIHH', corpo[:16])
        elif nome == b'data':
            pcm = corpo
            break
        pos += 8 + tam + (tam & 1)
    if formato is None or pcm is None:
        raise AudioInvalido('O áudio está incompleto.')
    tipo, canais, taxa, _, _, bits = formato
    if (tipo, canais, taxa, bits) != (1, 1, TAXA, 16):
        raise AudioInvalido('O áudio precisa ser WAV de 16 kHz, mono, 16 bits.')
    pcm = pcm[: len(pcm) // 2 * 2]
    if len(pcm) // 2 > MAX_SEGUNDOS * TAXA:
        raise AudioInvalido(f'O áudio passa de {MAX_SEGUNDOS} segundos.')
    if len(pcm) < TAXA // 5 * 2:
        raise AudioInvalido('O áudio é curto demais.')
    import numpy as np
    return np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768.0


def _carregar():
    global _modelo
    if _modelo is None:
        from faster_whisper import WhisperModel
        _modelo = WhisperModel(str(pasta()), device='cpu', compute_type='int8', cpu_threads=max(2, min(6, (os.cpu_count() or 4) - 1)))
    return _modelo


def dica(nomes, limite: int = 600) -> str:
    """Vocabulário do catálogo (peças e tipos de defeito) que ajuda o Whisper a acertar os termos."""
    return ('Defeitos de pintura e montagem: ' + ', '.join(dict.fromkeys(n.strip() for n in nomes if n and n.strip())))[:limite]


def transcrever(audio, idioma: str = 'pt', nomes=()) -> str:
    """Texto falado no áudio (amostras float32 de 16 kHz). Um pedido de cada vez: o modelo usa os núcleos todos."""
    if idioma not in IDIOMAS:
        idioma = 'pt'
    with _trava:
        segmentos, _ = _carregar().transcribe(audio, language=idioma, beam_size=5, vad_filter=True, condition_on_previous_text=False,
                                              initial_prompt=dica(nomes) if nomes else None)
        texto = ' '.join(s.text.strip() for s in segmentos)
    return re.sub(r'\s+', ' ', texto).strip()
