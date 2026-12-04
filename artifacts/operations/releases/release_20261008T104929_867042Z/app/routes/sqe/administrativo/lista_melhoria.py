"""Compatibility shim for legacy SQE master-list imports.

Older deployments may still import this module path directly. Re-export the
shared Lista Mestra handlers so all environments use the same implementation.
"""

from .lista_mestra import (  # noqa: F401
    sq_lista_mestra_melhoria,
    sq_lista_mestra_melhoria_bqr_detail,
    sq_lista_mestra_melhoria_data,
    sq_lista_mestra_melhoria_delete,
    sq_lista_mestra_melhoria_export,
    sq_lista_mestra_melhoria_import,
    sq_lista_mestra_melhoria_save,
)
