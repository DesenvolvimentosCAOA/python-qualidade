"""SQE > Reclamações > Pendências: leitura e gravação em pendencias_sqe (sem HTTP).

A regra é compartilhada com a Logística em app/services/pendencias_gravacao.py."""
from __future__ import annotations

from app.services.pendencias_gravacao import Pendencias, aberta, bqrs_da_consulta, campos_de_informacao, preparar  # noqa: F401

_pendencias = Pendencias('pendencias_sqe')
abrir = _pendencias.abrir
salvar = _pendencias.salvar
buscar = _pendencias.buscar
situacao_por_bqr = _pendencias.situacao_por_bqr
