"""SQE > Reclamações > ID: evidencias.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
import sys
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
from .base import VIDEO_TRANSCODE_TIMEOUT_SECONDS, VIDEO_UPLOAD_EXTENSIONS
from app.services.sqe.reclamacoes.id import evidencias as _servico
from app.services.sqe.reclamacoes.id.evidencias import (
    _bqr_slug_for_filename,
    _infer_upload_extension,
    _next_available_file_path,
    _sanitize_windows_folder_name,
    _save_uploaded_video_passthrough,
)

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


_FFMPEG_EXECUTABLE_CACHE: str | None = None


def _evidence_tipo_dir(tipo_text: str) -> str:
    tipo = (tipo_text or '').strip().upper()
    if 'SUB' in tipo:
        return 'SUBPARTE'
    return 'MELHORIA' if 'MELHORIA' in tipo else 'REPOSICAO'


def _resolve_evidence_target_dir(bqr: str, tipo_text: str) -> tuple[str, str]:
    safe_folder_name = _sanitize_windows_folder_name(bqr)
    if not safe_folder_name:
        raise ValueError('Nome de pasta inválido a partir do BQR informado.')
    subdir = _evidence_tipo_dir(tipo_text)
    target_dir = os.path.join(_pkg.EVIDENCIAS_BASE_DIR, subdir, safe_folder_name)
    return target_dir, subdir


def _is_video_upload(filename: str, mime_type: str) -> bool:
    return _servico._is_video_upload(filename, mime_type, VIDEO_UPLOAD_EXTENSIONS=VIDEO_UPLOAD_EXTENSIONS)


def _resolve_ffmpeg_executable() -> str:
    global _FFMPEG_EXECUTABLE_CACHE
    if _FFMPEG_EXECUTABLE_CACHE and os.path.isfile(_FFMPEG_EXECUTABLE_CACHE):
        return _FFMPEG_EXECUTABLE_CACHE

    env_ffmpeg = str(os.environ.get('FFMPEG_BINARY') or '').strip()
    if env_ffmpeg and os.path.isfile(env_ffmpeg):
        _FFMPEG_EXECUTABLE_CACHE = env_ffmpeg
        return env_ffmpeg

    ffmpeg_on_path = shutil.which('ffmpeg')
    if ffmpeg_on_path:
        _FFMPEG_EXECUTABLE_CACHE = ffmpeg_on_path
        return ffmpeg_on_path

    try:
        import imageio_ffmpeg  # type: ignore

        imageio_ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        imageio_ffmpeg_bin = ''

    if imageio_ffmpeg_bin and os.path.isfile(imageio_ffmpeg_bin):
        _FFMPEG_EXECUTABLE_CACHE = imageio_ffmpeg_bin
        return imageio_ffmpeg_bin

    raise RuntimeError(
        'FFmpeg não encontrado para processar vídeos. Instale ffmpeg no sistema '
        'ou a dependência Python imageio-ffmpeg.'
    )


def _transcode_uploaded_video_to_mp4(file_storage, out_path: str) -> str:
    return _servico._transcode_uploaded_video_to_mp4(
        file_storage,
        out_path,
        VIDEO_TRANSCODE_TIMEOUT_SECONDS=VIDEO_TRANSCODE_TIMEOUT_SECONDS,
        _resolve_ffmpeg_executable=_resolve_ffmpeg_executable)


def _save_uploaded_media_file(file_storage, out_path: str, mime_type: str) -> str:
    return _servico._save_uploaded_media_file(
        file_storage,
        out_path,
        mime_type,
        _is_video_upload=_is_video_upload,
        _transcode_uploaded_video_to_mp4=_transcode_uploaded_video_to_mp4)
