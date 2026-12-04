"""Nacionais routes package."""
# Attach routes by importing submodules
# Controle › Registros de BQR (NBR) foi recriado em 23/10/2026 a pedido do usuário; somente leitura.
# Out/2026: Nacionais recomeça do zero; só o Job Allotment continua (Controle, Reclamações, Pendências,
# RNC/AQ, Triagem e Registro de Fornecedor foram removidos; cópia em D:\Backup_QAPP\remocoes\nacionais_*).
from . import index  # noqa: F401
from . import banco_dados  # noqa: F401
from . import controle  # noqa: F401
from . import idf  # noqa: F401
from . import idf_pre_fechamento  # noqa: F401
