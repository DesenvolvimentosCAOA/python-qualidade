"""Regras de negocio de sqe > reclamacoes > id > evidencias (sem HTTP).

A implementação é compartilhada com a Logística em app/services/evidencias.py; os nomes antigos continuam aqui."""
from __future__ import annotations

from app.services.evidencias import (  # noqa: F401
    _save_uploaded_media_file,
    _save_uploaded_video_passthrough,
    _transcode_uploaded_video_to_mp4,
    bqr_slug_for_filename as _bqr_slug_for_filename,
    infer_upload_extension as _infer_upload_extension,
    is_video_upload as _is_video_upload,
    next_available_file_path as _next_available_file_path,
    sanitize_windows_folder_name as _sanitize_windows_folder_name,
)
