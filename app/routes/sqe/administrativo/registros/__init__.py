"""SQE > Administrativo > Registros (BQRs ativos e arquivo).

O antigo registros.py foi dividido por responsabilidade (base, consultas, normalizacao, edicao, importacao, acoes,
rotas_registros, rotas_arquivo). Este __init__ reexporta todos os nomes (bqr_corrections, api/bi e testes importam daqui) e é o
ponto onde os testes substituem _update_galpao_for_bqr, _get_conn, DB_PATH etc.: os módulos leem esses nomes de _pkg em tempo de chamada.
"""
from app.access_control import get_profile_and_permissions
from .base import (
    BRAND_CODES,
    BRAND_DISPLAY,
    CANONICAL_TYPES,
    DATE_SQL_EXPR,
    DB_PATH,
    EDITABLE_BQR_FIELDS,
    EDITABLE_BQR_INTEGER_FIELDS,
    GALPAO_EDIT_TABLES,
    HEADER_ALIASES,
    LIST_COLUMNS,
    SORT_COLUMNS,
    SQLITE_BUSY_RETRIES,
    SQLITE_BUSY_RETRY_SLEEP_SECONDS,
    SQLITE_BUSY_TIMEOUT_MS,
    SUBPARTES_EDIT_FIELD_MAP,
    TABLE_LABELS,
    _get_conn,
    _is_locked_error,
)
from .normalizacao import (
    _base_prefix_for_tipo,
    _bqr_tipo_duplicate_key,
    _brand_code,
    _canonical_tipo,
    _coerce_int,
    _compose_bqr_prefix,
    _normalize_bqr_candidate,
    _normalize_brand,
    _normalize_import_row,
    _normalized_types_on_tables,
    _parse_sequence_year,
    _remove_evidence_tree,
)
from .consultas import (
    _base_rows_sql,
    _build_where_clause,
    _export_table_rows,
    _fetch_filter_options,
    _order_clause,
    _query_table_rows,
)
from .edicao import (
    _normalize_edit_payload,
    _quote_identifier,
    _refresh_ckd_titles,
    _source_bqr_for_record,
    _table_columns,
    _update_bqr_information,
    _update_by_bqr,
    _update_galpao_for_bqr,
    _update_master_lists_for_bqr,
)
from .importacao import (
    _import_into_table,
    _load_import_rows,
    _resolve_existing_row_id,
)
from .acoes import (
    _archive_record,
    _clear_records_table,
    _require_admin_json,
)
from .rotas_registros import (
    sq_registros,
    sq_registros_archive,
    sq_registros_archive_bulk,
    sq_registros_clear_table,
    sq_registros_data,
    sq_registros_delete,
    sq_registros_detail,
    sq_registros_export,
    sq_registros_import,
    sq_registros_update,
)
from .rotas_arquivo import (
    sq_registros_arquivo_clear_table,
    sq_registros_arquivo_data,
    sq_registros_arquivo_delete,
    sq_registros_arquivo_detail,
    sq_registros_arquivo_export,
    sq_registros_arquivo_import,
    sq_registros_arquivo_update,
)
