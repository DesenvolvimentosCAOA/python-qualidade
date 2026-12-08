"""SQE > Reclamações > ID (CKD e Subpartes).

O antigo id.py foi dividido por responsabilidade (base, report_diario, evidencias, schema, rotas_ckd, rotas_subpartes,
rotas_evidencias). Este __init__ reexporta todos os nomes (outras áreas, testes e scripts importam daqui) e é o ponto onde
testes substituem EVIDENCIAS_BASE_DIR / DB_PATH: os módulos leem esses nomes de _pkg em tempo de chamada.
"""
from .base import (
    BQR_SEQUENCE_FLOORS,
    DB_PATH,
    DB_PATH_NACIONAIS,
    EVIDENCIAS_BASE_DIR,
    LEGACY_DB_PATH,
    REPORT_DIARIO_ALLOWED_PER_PAGE,
    REPORT_DIARIO_ALLOWED_RANGES,
    REPORT_DIARIO_DEFAULT_PER_PAGE,
    REPORT_DIARIO_DEFAULT_RANGE,
    REPORT_DIARIO_EXCEL_DATETIME_FORMAT,
    SQE_MIGRATION_TABLES,
    VIDEO_TRANSCODE_TIMEOUT_SECONDS,
    VIDEO_UPLOAD_EXTENSIONS,
    _SQE_DB_READY,
    _copy_table_data,
    _ensure_sqe_db_ready,
    _format_datetime_br,
    _get_conn,
    _get_logged_user_colaborador,
    _get_logged_username,
    _is_pn_nacional,
    _migrate_dates,
    _parse_any_datetime,
    _quote_identifier,
    _table_exists,
)
from .report_diario import (
    _normalize_report_diario_range,
    _normalize_report_diario_status,
    _paginate_report_diario_items,
    _parse_report_diario_page,
    _parse_report_diario_per_page,
    _query_report_diario_reposicao,
    _report_diario_excel_datetime,
    _report_diario_excel_number,
    _resolve_report_diario_window,
    sq_reclamacoes_report_diario,
    sq_reclamacoes_report_diario_data,
    sq_reclamacoes_report_diario_export,
)
from .evidencias import (
    _FFMPEG_EXECUTABLE_CACHE,
    _bqr_slug_for_filename,
    _evidence_tipo_dir,
    _infer_upload_extension,
    _is_video_upload,
    _next_available_file_path,
    _resolve_evidence_target_dir,
    _resolve_ffmpeg_executable,
    _sanitize_windows_folder_name,
    _save_uploaded_media_file,
    _save_uploaded_video_passthrough,
    _transcode_uploaded_video_to_mp4,
)
from .schema import (
    _bqr_sequence_floor,
    _brand_code_from_text,
    _brand_key_from_text,
    _brand_label_from_key,
    _ddl_id_ckd,
    _ddl_id_subpartes,
    _extract_seq_from_bqr,
    _next_subparte_bqr,
    _reserve_next_numbers,
    _smallest_missing_positive,
    _smallest_missing_seq_from,
    _used_existing_id_anos,
    _used_existing_prefix_seqs,
    _used_existing_subparte_prefix_seqs,
    ensure_id_ckd_arquivo_table,
    ensure_id_ckd_sequence_table,
    ensure_id_ckd_table,
    ensure_id_ckd_tables,
    ensure_id_subpartes_arquivo_table,
    ensure_id_subpartes_table,
    ensure_id_subpartes_tables,
    migrate_id_ckd_table,
)
from .rotas_ckd import (
    reclamacoes_id_sqe,
    reclamacoes_id_submit,
)
from .rotas_subpartes import (
    reclamacoes_id_subpartes_list,
    reclamacoes_id_subpartes_submit,
)
from .rotas_evidencias import (
    reclamacoes_id_create_evidence_folder,
    reclamacoes_id_upload_evidence_files,
)
