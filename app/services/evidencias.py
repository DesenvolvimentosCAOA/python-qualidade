"""Pastas e arquivos de evidência (fotos e vídeos) de SQE e Logística (sem HTTP).

Cada sistema decide a sua pasta base e o nome do subdiretório por tipo de ID; o resto é comum:
nome seguro de pasta, nome do arquivo, extensão, compressão de vídeo para MP4 e remoção da pasta."""
from __future__ import annotations
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile

from app.services import midia

VIDEO_UPLOAD_EXTENSIONS = {'.mp4', '.mov', '.webm', '.avi', '.mkv', '.m4v', '.3gp'}
VIDEO_TRANSCODE_TIMEOUT_SECONDS = 300
_FFMPEG_EXECUTABLE_CACHE: str | None = None


def sanitize_windows_folder_name(name: str) -> str:
    """Return a safe folder name for Windows paths."""
    raw = str(name or '').strip()
    if not raw:
        return ''
    # Replace invalid filename chars and trim unsupported endings
    safe = re.sub(r'[<>:"/\\|?*]', '-', raw)
    safe = safe.rstrip(' .')
    return safe


def bqr_slug_for_filename(bqr: str) -> str:
    safe = sanitize_windows_folder_name(bqr).lower()
    safe = safe.replace(' ', '-')
    safe = re.sub(r'[^a-z0-9-]+', '-', safe)
    safe = re.sub(r'-{2,}', '-', safe).strip('-')
    return safe


def next_available_file_path(folder: str, stem: str, ext: str) -> str:
    ext_norm = (ext or '').strip().lower()
    base_name = f'{stem}{ext_norm}'
    candidate = os.path.join(folder, base_name)
    if not os.path.exists(candidate):
        return candidate
    idx = 2
    while True:
        candidate = os.path.join(folder, f'{stem}-{idx}{ext_norm}')
        if not os.path.exists(candidate):
            return candidate
        idx += 1


def infer_upload_extension(filename: str, mime_type: str) -> str:
    ext = (os.path.splitext(filename or '')[1] or '').strip().lower()
    if ext:
        return ext

    mime_clean = (mime_type or '').split(';', 1)[0].strip().lower()
    guessed = mimetypes.guess_extension(mime_clean, strict=False) if mime_clean else ''
    guessed = (guessed or '').strip().lower()
    if guessed == '.jpe':
        guessed = '.jpg'
    if guessed:
        return guessed

    if mime_clean.startswith('video/'):
        return '.mp4'
    if mime_clean.startswith('image/'):
        return '.jpg'
    return ''


def is_video_upload(filename: str, mime_type: str, *, VIDEO_UPLOAD_EXTENSIONS) -> bool:
    mime_clean = (mime_type or '').split(';', 1)[0].strip().lower()
    if mime_clean.startswith('video/'):
        return True
    ext = (os.path.splitext(filename or '')[1] or '').strip().lower()
    return ext in VIDEO_UPLOAD_EXTENSIONS


def _transcode_uploaded_video_to_mp4(file_storage, out_path: str, *, VIDEO_TRANSCODE_TIMEOUT_SECONDS, _resolve_ffmpeg_executable) -> str:
    ffmpeg_bin = _resolve_ffmpeg_executable()
    source_name = str(getattr(file_storage, 'filename', '') or '').strip()
    source_ext = (os.path.splitext(source_name)[1] or '').strip().lower()
    if not source_ext:
        source_ext = '.bin'

    target_out_path = os.path.splitext(out_path)[0] + '.mp4'
    os.makedirs(os.path.dirname(target_out_path), exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='sqe-video-') as tmp_dir:
        temp_input = os.path.join(tmp_dir, f'input{source_ext}')
        temp_output = os.path.join(tmp_dir, 'output.mp4')
        file_storage.save(temp_input)

        cmd = [
            ffmpeg_bin,
            '-y',
            '-hide_banner',
            '-loglevel',
            'error',
            '-i',
            temp_input,
            '-map',
            '0:v:0',
            '-map',
            '0:a?',
            '-c:v',
            'libx264',
            '-preset',
            'veryfast',
            '-crf',
            '28',
            '-pix_fmt',
            'yuv420p',
            '-movflags',
            '+faststart',
            '-c:a',
            'aac',
            '-b:a',
            '128k',
            '-ac',
            '2',
            '-ar',
            '48000',
            temp_output,
        ]

        try:
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=VIDEO_TRANSCODE_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Tempo limite excedido ao comprimir vídeo para MP4.') from exc

        if proc.returncode != 0 or not os.path.isfile(temp_output) or os.path.getsize(temp_output) <= 0:
            ffmpeg_error = (proc.stderr or proc.stdout or '').strip()
            raise RuntimeError(f'Falha ao comprimir vídeo para MP4: {ffmpeg_error or "erro desconhecido"}')

        shutil.copy2(temp_output, target_out_path)

    return target_out_path


def _save_uploaded_video_passthrough(file_storage, out_path: str, mime_type: str) -> str:
    fallback_ext = infer_upload_extension(str(getattr(file_storage, 'filename', '') or ''), mime_type)
    if not fallback_ext:
        fallback_ext = '.mp4'

    folder = os.path.dirname(out_path)
    stem = os.path.splitext(os.path.basename(out_path))[0]
    fallback_path = next_available_file_path(folder, stem, fallback_ext)

    stream = getattr(file_storage, 'stream', None)
    if stream is not None:
        try:
            stream.seek(0)
        except Exception:
            pass

    file_storage.save(fallback_path)
    return fallback_path


def _save_uploaded_media_file(file_storage, out_path: str, mime_type: str, *, _is_video_upload, _transcode_uploaded_video_to_mp4) -> str:
    file_name = str(getattr(file_storage, 'filename', '') or '').strip()
    if _is_video_upload(file_name, mime_type):
        try:
            return _transcode_uploaded_video_to_mp4(file_storage, out_path)
        except RuntimeError:
            return _save_uploaded_video_passthrough(file_storage, out_path, mime_type)
    file_storage.save(out_path)
    return out_path


def resolver_ffmpeg() -> str:
    """Caminho do ffmpeg: variável FFMPEG_BINARY, PATH ou imageio-ffmpeg."""
    global _FFMPEG_EXECUTABLE_CACHE
    if _FFMPEG_EXECUTABLE_CACHE and os.path.isfile(_FFMPEG_EXECUTABLE_CACHE):
        return _FFMPEG_EXECUTABLE_CACHE
    candidatos = [str(os.environ.get('FFMPEG_BINARY') or '').strip(), shutil.which('ffmpeg') or '']
    for candidato in candidatos:
        if candidato and os.path.isfile(candidato):
            _FFMPEG_EXECUTABLE_CACHE = candidato
            return candidato
    try:
        import imageio_ffmpeg  # type: ignore

        candidato = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        candidato = ''
    if candidato and os.path.isfile(candidato):
        _FFMPEG_EXECUTABLE_CACHE = candidato
        return candidato
    raise RuntimeError(
        'FFmpeg não encontrado para processar vídeos. Instale ffmpeg no sistema '
        'ou a dependência Python imageio-ffmpeg.'
    )


def resolver_pasta_de_evidencias(base: str, bqr: str, subdir: str, rotulo: str) -> tuple[str, str]:
    """(pasta, subdir): <base>/<subdir>/<nome seguro do BQR>. `rotulo` aparece na mensagem de erro."""
    nome = sanitize_windows_folder_name(bqr)
    if not nome:
        raise ValueError(f'Nome de pasta inválido a partir do {rotulo} informado.')
    return os.path.join(base, subdir, nome), subdir


def remover_pasta_de_evidencias(bqr: str, tipo_id: str, *, resolver) -> tuple[bool, str]:
    """(removida, caminho). `resolver(bqr, tipo)` devolve (pasta, subdir)."""
    if not bqr:
        return False, ''
    try:
        pasta, _subdir = resolver(bqr, tipo_id or '')
    except Exception:
        return False, ''
    if not os.path.isdir(pasta):
        return False, pasta
    shutil.rmtree(pasta, ignore_errors=False)
    return True, pasta


def _eh_video(nome: str, mime: str) -> bool:
    return is_video_upload(nome, mime, VIDEO_UPLOAD_EXTENSIONS=VIDEO_UPLOAD_EXTENSIONS)


def _comprimir(arquivo, caminho: str) -> str:
    return _transcode_uploaded_video_to_mp4(
        arquivo, caminho, VIDEO_TRANSCODE_TIMEOUT_SECONDS=VIDEO_TRANSCODE_TIMEOUT_SECONDS,
        _resolve_ffmpeg_executable=resolver_ffmpeg)


def salvar_midia_enviada(arquivo, pasta: str, nome_base: str) -> str:
    """Grava foto ou vídeo no próximo nome livre (vídeo vira .mp4) e devolve o nome salvo."""
    return midia.salvar_midia(
        arquivo, pasta, nome_base, eh_video=_eh_video, extensao=infer_upload_extension,
        proximo_caminho=next_available_file_path,
        gravar=lambda f, caminho, mime: _save_uploaded_media_file(
            f, caminho, mime, _is_video_upload=_eh_video, _transcode_uploaded_video_to_mp4=_comprimir))
