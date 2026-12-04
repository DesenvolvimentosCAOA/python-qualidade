"""Compatibility shim for legacy SQE master-list imports.

Older deployments may still import this module path directly. Re-export the
shared Lista Mestra handlers and helpers so all environments use the same
implementation.
"""

from .lista_mestra import (  # noqa: F401
    delete_master_rows_by_bqrs,
    mark_master_reposicao_cancelado_by_bqr,
    sq_lista_mestra_reposicao,
    sq_lista_mestra_reposicao_arquivo,
    sq_lista_mestra_reposicao_arquivo_data,
    sq_lista_mestra_reposicao_arquivo_export,
    sq_lista_mestra_reposicao_arquivo_import,
    sq_lista_mestra_reposicao_bqr_detail,
    sq_lista_mestra_reposicao_data,
    sq_lista_mestra_reposicao_delete,
    sq_lista_mestra_reposicao_dms_preview,
    sq_lista_mestra_reposicao_export,
    sq_lista_mestra_reposicao_import,
    sq_lista_mestra_reposicao_save,
    sync_master_list_for_sqe_record,
)
